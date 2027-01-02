# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Chat end to end: a message through the simulated messaging API reaches the agent, which answers with hotels.

This exercises SNS, the message buffer and its Step Functions batcher, the chat runtime, Memory, the MCP runtime,
the Gateway and Bedrock.
"""

import time
import uuid

import pytest

from hotel_e2e import hotel_names, hotels_named_in, http, join_url, replies

REPLY_TIMEOUT_S = 120
POLL_S = 5
QUESTION = "Hello! Which hotels do you have? Please list them by name."

# From process_user_message in virtual_assistant_chat/agent.py
ERROR_REPLY = "having trouble processing your request"

# The demo's picker: MODEL_OPTIONS in packages/demo/src/components/chatbot/ChatInput.tsx.
# Amazon Ergo 1.0 is left out until the deploy accounts have access to it.
PICKER_MODELS = [
    "us.amazon.nova-micro-v1:0",
    "global.anthropic.claude-haiku-5-5",
    "global.openai.gpt-6-luna",
    "global.amazon.nova-2-lite-v1:0",
    "global.openai.gpt-6.1-terra",
    "global.xai.grok-4.7",
    "global.anthropic.claude-sonnet-5-6",
]


def ask(va_outputs, chat_user, assistant_id, done, **options):
    """Send QUESTION in a new conversation and poll until done(replies) or the timeout.

    Returns the reply texts and the conversation's messages.
    """
    username, token = chat_user
    conversation = str(uuid.uuid4())
    api = va_outputs["MessagingApiUrl"]

    sent = http(
        "POST",
        join_url(api, "messages"),
        token=token,
        body={"recipientId": assistant_id, "content": QUESTION, "conversationId": conversation, **options},
    )
    assert sent.status_code == 201, sent.text[:300]

    answers, messages = [], []
    deadline = time.monotonic() + REPLY_TIMEOUT_S
    while time.monotonic() < deadline and not done(answers):
        time.sleep(POLL_S)
        resp = http("GET", join_url(api, f"conversations/{conversation}/messages"), token=token)
        assert resp.status_code == 200, resp.text[:300]
        messages = resp.json()["messages"]
        answers = replies(messages, username)
    return answers, messages


def names_a_hotel(answers):
    return any(hotels_named_in(a, hotel_names()) for a in answers)


def assert_names_a_hotel(va_outputs, chat_user, assistant_id, **options):
    """Returns the reply messages that name a hotel."""
    answers, messages = ask(va_outputs, chat_user, assistant_id, names_a_hotel, **options)
    assert names_a_hotel(answers), f"no reply naming a hotel within {REPLY_TIMEOUT_S} s; replies: {answers}"
    return [m for m in messages if names_a_hotel(replies([m], chat_user[0]))]


@pytest.mark.model
def test_the_assistant_names_a_hotel(va_outputs, chat_user, assistant_id):
    assert_names_a_hotel(va_outputs, chat_user, assistant_id)


@pytest.mark.model
@pytest.mark.parametrize("model_id", PICKER_MODELS)
def test_each_picker_model_names_a_hotel(va_outputs, chat_user, assistant_id, model_id):
    # Most of these models reject a temperature, so sending one checks that the agent drops it.
    # The reply's modelId says which model the agent used.
    named = assert_names_a_hotel(va_outputs, chat_user, assistant_id, modelId=model_id, temperature=0.2)
    wrote = {m.get("modelId") for m in named}
    assert wrote == {model_id}, f"picked {model_id}, but the replies naming a hotel carry modelId {wrote}"


@pytest.mark.model
def test_the_picker_model_is_the_one_called(va_outputs, chat_user, assistant_id):
    """A model Bedrock does not have gets the error reply, so modelId is not ignored in favour of the default."""

    def failed(answers):
        return any(ERROR_REPLY in a for a in answers)

    answers, _ = ask(va_outputs, chat_user, assistant_id, failed, modelId="global.example.no-such-model")
    assert failed(answers), f"no error reply within {REPLY_TIMEOUT_S} s; replies: {answers}"
