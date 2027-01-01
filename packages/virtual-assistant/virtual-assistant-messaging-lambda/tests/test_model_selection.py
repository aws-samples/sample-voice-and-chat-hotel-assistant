# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The model and temperature a sender picks go from the buffered message to the AgentCore request."""

import importlib
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from boto3.dynamodb.types import TypeSerializer
from virtual_assistant_common.models.messaging import MessageEvent

from virtual_assistant_messaging_lambda.handlers import invoke_agentcore
from virtual_assistant_messaging_lambda.handlers.message_buffer_handler import convert_floats_to_decimal


@pytest.fixture
def prepare_processing(monkeypatch):
    monkeypatch.setenv("MESSAGE_BUFFER_TABLE", "buffer")
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
    monkeypatch.delenv("MODEL_TEMPERATURE", raising=False)
    module = importlib.import_module("virtual_assistant_messaging_lambda.handlers.prepare_processing")
    monkeypatch.setattr(module, "dynamodb", MagicMock())
    return module


def request_for(prepare_processing, *picks):
    """The AgentCore request sent for a batch of messages, one per (model ID, temperature) pick."""
    messages = [
        MessageEvent(
            message_id=f"m{i}",
            conversation_id="conversation",
            sender_id="user",
            recipient_id="hotel-assistant",
            content="Hello",
            timestamp="2026-12-31T00:00:00Z",
            model_id=model_id,
            temperature=temperature,
        ).model_dump()
        for i, (model_id, temperature) in enumerate(picks)
    ]
    item = convert_floats_to_decimal({"user_id": "user", "messages": messages})
    prepare_processing.dynamodb.get_item.return_value = {"Item": TypeSerializer().serialize(item)["M"]}

    context = MagicMock()
    marked = prepare_processing.lambda_handler(
        {"user_id": "user", "conversation_id": "conversation", "session_id": "conversation"}, context
    )
    with (
        patch.object(invoke_agentcore, "platform_router", AsyncMock()),
        patch.object(invoke_agentcore, "AgentCoreClient") as client,
    ):
        client.return_value.invoke_agent.return_value = MagicMock(success=True)
        invoke_agentcore.lambda_handler(
            # Step Functions passes the state on as JSON
            {"user_id": "user", "session_id": "conversation", "marked_messages": json.loads(json.dumps(marked))},
            context,
        )
    return client.return_value.invoke_agent.call_args.args[0]


def test_the_newest_messages_pick_reaches_agentcore(prepare_processing):
    request = request_for(prepare_processing, ("us.amazon.nova-micro-v1:0", 0.7), ("global.xai.grok-4.7", 0.0))

    assert (request.model_id, request.temperature) == ("global.xai.grok-4.7", 0.0)


def test_without_a_pick_the_runtime_uses_its_defaults(prepare_processing):
    request = request_for(prepare_processing, (None, None))

    assert (request.model_id, request.temperature) == (None, None)
