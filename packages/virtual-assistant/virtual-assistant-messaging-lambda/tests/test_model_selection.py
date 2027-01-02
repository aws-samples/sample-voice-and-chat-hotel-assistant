# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The model and temperature a sender picks go from the buffered message to the AgentCore request."""

import importlib
import json
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from boto3.dynamodb.types import TypeSerializer

from virtual_assistant_messaging_lambda.handlers import invoke_agentcore
from virtual_assistant_messaging_lambda.services import agentcore_client


@pytest.fixture
def prepare_processing(monkeypatch):
    monkeypatch.setenv("MESSAGE_BUFFER_TABLE", "buffer")
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
    monkeypatch.delenv("MODEL_TEMPERATURE", raising=False)
    module = importlib.import_module("virtual_assistant_messaging_lambda.handlers.prepare_processing")
    monkeypatch.setattr(module, "dynamodb", MagicMock())
    return module


def sns_event(*picks):
    """An SNS event with one message per (model ID, temperature) pick, as the messaging backend publishes it."""
    records = []
    for i, (model_id, temperature) in enumerate(picks):
        body = {
            "messageId": f"m{i}",
            "conversationId": "conversation",
            "senderId": "user",
            "recipientId": "hotel-assistant",
            "content": "Hello",
            "timestamp": "2026-12-31T00:00:00+00:00",
            "status": "sent",
        }
        if model_id is not None:
            body["modelId"] = model_id
        if temperature is not None:
            body["temperature"] = temperature
        sns = {"Message": json.dumps(body), "MessageId": f"sns{i}", "Timestamp": body["timestamp"]}
        sns["TopicArn"] = "arn:aws:sns:us-east-1:123456789012:messages"
        records.append({"EventSource": "aws:sns", "Sns": sns})
    return {"Records": records}


def payload_for(prepare_processing, monkeypatch, *picks):
    """The AgentCore payload for a batch of messages, one per (model ID, temperature) pick."""
    monkeypatch.setenv("MESSAGE_BUFFER_TABLE", "buffer")
    monkeypatch.setenv("BATCHER_STATE_MACHINE_ARN", "arn:aws:states:us-east-1:123456789012:stateMachine:batcher")
    monkeypatch.setenv("AGENTCORE_RUNTIME_ARN", "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/chat")
    message_buffer_handler = importlib.import_module(
        "virtual_assistant_messaging_lambda.handlers.message_buffer_handler"
    )
    context = MagicMock()
    with (
        patch.object(message_buffer_handler, "dynamodb") as dynamodb,
        patch.object(message_buffer_handler, "sfn_client") as sfn,
    ):
        sfn.start_execution.return_value = {"executionArn": "execution"}
        message_buffer_handler.lambda_handler(sns_event(*picks), context)
    messages = [
        message
        for call in dynamodb.Table.return_value.update_item.call_args_list
        for message in call.kwargs["ExpressionAttributeValues"].get(":msg", [])
    ]
    prepare_processing.dynamodb.get_item.return_value = {
        "Item": TypeSerializer().serialize({"messages": messages})["M"]
    }
    marked = prepare_processing.lambda_handler(
        {"user_id": "user", "conversation_id": "conversation", "session_id": "conversation"}, context
    )
    with (
        patch.object(invoke_agentcore, "platform_router", AsyncMock()),
        patch.object(agentcore_client.boto3, "client") as boto_client,
    ):
        response = boto_client.return_value.invoke_agent_runtime
        response.return_value = {"response": BytesIO(b'{"success": true, "message_id": "m0"}')}
        invoke_agentcore.lambda_handler(
            # Step Functions passes the state on as JSON
            {"user_id": "user", "session_id": "conversation", "marked_messages": json.loads(json.dumps(marked))},
            context,
        )
    return json.loads(response.call_args.kwargs["payload"])


def test_the_newest_messages_pick_reaches_agentcore(prepare_processing, monkeypatch):
    payload = payload_for(
        prepare_processing, monkeypatch, ("us.amazon.nova-micro-v1:0", 0.7), ("global.xai.grok-4.7", 0.0)
    )

    assert (payload["modelId"], payload["temperature"]) == ("global.xai.grok-4.7", 0.0)


def test_without_a_pick_the_runtime_uses_its_defaults(prepare_processing, monkeypatch):
    payload = payload_for(prepare_processing, monkeypatch, (None, None))

    assert (payload["modelId"], payload["temperature"]) == (None, None)
