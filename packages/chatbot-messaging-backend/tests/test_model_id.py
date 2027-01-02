# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The picked model reaches the SNS body, and a reply's model ID is stored and returned."""

import json
from unittest.mock import MagicMock, Mock, patch

import pytest

from chatbot_messaging_backend.handlers.lambda_handler import app, get_messages
from chatbot_messaging_backend.services.message_service import MessageService
from chatbot_messaging_backend.utils.repository import MessageRepository
from chatbot_messaging_backend.utils.sns_publisher import SNSPublisher


def send(**pick):
    """Send one message through the real publisher; returns the repository, its DynamoDB client and the SNS body."""
    dynamodb = MagicMock()
    repository = MessageRepository(table_name="messages", dynamodb_client=dynamodb)
    publisher = SNSPublisher(topic_arn="arn:aws:sns:us-east-1:123456789012:messages")
    publisher._sns_client = MagicMock()
    publisher._sns_client.publish.return_value = {"MessageId": "sns-1"}
    MessageService(repository, publisher).send_message("user", "hotel-assistant", "Hello", **pick)
    return repository, dynamodb, json.loads(publisher._sns_client.publish.call_args.kwargs["Message"])


def test_the_pick_is_published():
    _, _, body = send(model_id="global.xai.grok-4.7", temperature=0.0)

    assert (body["modelId"], body["temperature"]) == ("global.xai.grok-4.7", 0.0)


def test_nothing_is_published_without_a_pick():
    _, _, body = send()

    assert not {"modelId", "temperature"} & body.keys()


@pytest.mark.parametrize("model_id", ["global.xai.grok-4.7", None])
def test_get_returns_the_stored_model_id(model_id, monkeypatch):
    monkeypatch.setenv("DYNAMODB_TABLE_NAME", "messages")
    monkeypatch.setenv("SNS_TOPIC_ARN", "arn:aws:sns:us-east-1:123456789012:messages")
    repository, dynamodb, _ = send(model_id=model_id)
    item = dynamodb.put_item.call_args.kwargs["Item"]
    dynamodb.query.return_value = {"Items": [item]}
    dynamodb.update_item.return_value = {"Attributes": item}

    with (
        patch.object(app, "current_event", Mock(query_string_parameters=None), create=True),
        patch("chatbot_messaging_backend.handlers.lambda_handler.extract_sender_id_from_jwt", return_value="user"),
        patch("chatbot_messaging_backend.handlers.lambda_handler.MessageRepository", return_value=repository),
    ):
        returned = get_messages(item["conversationId"]["S"])["messages"][0]

    assert returned.get("modelId") == model_id
    assert ("modelId" in returned) is (model_id is not None)
    assert repository.get_message_by_id("id").model_id == model_id
    assert repository.update_message_status("id", Mock(value="read"), "now").model_id == model_id
