# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Messages for different conversations of one user never share a buffer row or a session.

Regression for the e2e race where a message for conversation B arrived while the buffer row for
conversation A of the same user still existed. The row was keyed by user_id alone and kept A's
session_id, so B was processed in A's session and answered in conversation A.

These tests run the handlers against a moto DynamoDB table with the deployed key schema
(user_id + conversation_id) and feed each handler the payload the state machine sends it.
"""

import importlib
import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import boto3
import pytest
from moto import mock_aws

# handlers/__init__.py re-exports each lambda_handler under its module's name, so import the modules by path.
delete_processed_messages = importlib.import_module(
    "virtual_assistant_messaging_lambda.handlers.delete_processed_messages"
)
invoke_agentcore = importlib.import_module("virtual_assistant_messaging_lambda.handlers.invoke_agentcore")
message_buffer_handler = importlib.import_module("virtual_assistant_messaging_lambda.handlers.message_buffer_handler")
with patch.dict(os.environ, {"MESSAGE_BUFFER_TABLE": "test-conversation-buffer"}):  # read at import
    prepare_processing = importlib.import_module("virtual_assistant_messaging_lambda.handlers.prepare_processing")

TABLE = "test-conversation-buffer"
STATE_MACHINE = "arn:aws:states:us-east-1:123456789012:stateMachine:test-batcher"
USER = "e2e-user"


def sns_event(message_id: str, conversation_id: str, content: str) -> dict:
    message = {
        "messageId": message_id,
        "conversationId": conversation_id,
        "senderId": USER,
        "recipientId": "assistant",
        "content": content,
        "timestamp": "2026-12-31T21:25:10.734Z",
        "platform": "web",
    }
    return {
        "Records": [
            {
                "EventSource": "aws:sns",
                "Sns": {"MessageId": f"sns-{message_id}", "Message": json.dumps(message), "Timestamp": "t"},
            }
        ]
    }


@pytest.fixture
def buffer():
    """A buffer table with the deployed key schema, wired into every handler under test."""
    with (
        # shortcut: moto 5.2.7 fails to patch the smithy HTTP client that the shared workspace venv can hold
        # (smithy-core from the LiveKit package lacks list_async). These tests use boto3 only, so skip that
        # patching; drop this line once moto and smithy-core agree.
        patch("moto.core.models.smithy_http_stubber.start"),
        mock_aws(),
        patch.dict(os.environ, {"MESSAGE_BUFFER_TABLE": TABLE, "BATCHER_STATE_MACHINE_ARN": STATE_MACHINE}),
    ):
        resource = boto3.resource("dynamodb", region_name="us-east-1")
        table = resource.create_table(
            TableName=TABLE,
            KeySchema=[
                {"AttributeName": "user_id", "KeyType": "HASH"},
                {"AttributeName": "conversation_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "conversation_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        sfn = MagicMock()
        sfn.start_execution.return_value = {"executionArn": "arn:execution"}
        with (
            patch.object(message_buffer_handler, "dynamodb", resource),
            patch.object(message_buffer_handler, "sfn_client", sfn),
            patch.object(delete_processed_messages, "dynamodb", resource),
            patch.object(prepare_processing, "dynamodb", boto3.client("dynamodb", region_name="us-east-1")),
            patch.object(prepare_processing, "MESSAGE_BUFFER_TABLE", TABLE),
        ):
            yield table, sfn


def row(table, conversation_id: str) -> dict | None:
    return table.get_item(Key={"user_id": USER, "conversation_id": conversation_id}).get("Item")


def started_inputs(sfn) -> list[dict]:
    return [json.loads(call.kwargs["input"]) for call in sfn.start_execution.call_args_list]


def test_messages_for_the_same_conversation_batch_in_one_row_and_one_workflow(buffer):
    table, sfn = buffer

    message_buffer_handler.lambda_handler(sns_event("m1", "conv-a", "Hola"), MagicMock())
    message_buffer_handler.lambda_handler(sns_event("m2", "conv-a", "¿quién es el chef?"), MagicMock())

    item = row(table, "conv-a")
    assert [m["message_id"] for m in item["messages"]] == ["m1", "m2"]
    assert item["session_id"] == "conv-a"
    assert started_inputs(sfn) == [{"user_id": USER, "conversation_id": "conv-a"}]


def test_a_second_conversation_while_the_first_row_exists_gets_its_own_row_session_and_workflow(buffer):
    table, sfn = buffer

    message_buffer_handler.lambda_handler(sns_event("m1", "conv-a", "Hola"), MagicMock())
    # Conversation A's workflow has taken its message and is waiting on the agent, so its row is still there.
    prepare_processing.lambda_handler({"user_id": USER, "conversation_id": "conv-a"}, MagicMock())

    message_buffer_handler.lambda_handler(sns_event("m2", "conv-b", "¿quién es el chef?"), MagicMock())

    a, b = row(table, "conv-a"), row(table, "conv-b")
    assert [m["message_id"] for m in a["messages"]] == ["m1"]
    assert [m["message_id"] for m in b["messages"]] == ["m2"]
    assert b["session_id"] == "conv-b"
    assert started_inputs(sfn) == [
        {"user_id": USER, "conversation_id": "conv-a"},
        {"user_id": USER, "conversation_id": "conv-b"},
    ]
    names = [call.kwargs["name"] for call in sfn.start_execution.call_args_list]
    assert len(set(names)) == 2 and all(len(name) <= 80 for name in names)

    # Finishing conversation A leaves conversation B's buffered message alone.
    delete_processed_messages.lambda_handler({"user_id": USER, "conversation_id": "conv-a"}, MagicMock())
    assert row(table, "conv-a") is None
    assert [m["message_id"] for m in row(table, "conv-b")["messages"]] == ["m2"]


def test_the_agent_is_invoked_and_replies_in_the_messages_conversation(buffer):
    table, _ = buffer
    message_buffer_handler.lambda_handler(sns_event("m1", "conv-a", "Hola"), MagicMock())
    prepare_processing.lambda_handler({"user_id": USER, "conversation_id": "conv-a"}, MagicMock())
    message_buffer_handler.lambda_handler(sns_event("m2", "conv-b", "¿quién es el chef?"), MagicMock())

    # What conversation B's execution does: GetMessages sets $session_id from its row, then
    # PrepareProcessing and InvokeAgentCore run with it.
    session_id = row(table, "conv-b")["session_id"]
    marked = prepare_processing.lambda_handler(
        {"user_id": USER, "conversation_id": "conv-b", "session_id": session_id}, MagicMock()
    )

    client = MagicMock()
    client.invoke_agent.return_value = MagicMock(success=True)
    with (
        patch.object(invoke_agentcore.platform_router, "update_message_status", AsyncMock()),
        patch.object(invoke_agentcore, "AgentCoreClient", return_value=client),
    ):
        invoke_agentcore.lambda_handler(
            {"user_id": USER, "session_id": session_id, "marked_messages": marked, "task_token": "token"},
            MagicMock(),
        )

    request = client.invoke_agent.call_args[0][0]
    # The chat agent posts its reply to conversationId (it becomes the AgentCore session id).
    assert request.conversation_id == "conv-b"
    assert request.message_ids == ["m2"]
    assert request.prompt == "¿quién es el chef?"
