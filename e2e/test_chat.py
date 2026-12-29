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


@pytest.mark.model
def test_the_assistant_names_a_hotel(va_outputs, chat_user, assistant_id):
    username, token = chat_user
    conversation = str(uuid.uuid4())
    api = va_outputs["MessagingApiUrl"]

    sent = http(
        "POST",
        join_url(api, "messages"),
        token=token,
        body={"recipientId": assistant_id, "content": QUESTION, "conversationId": conversation},
    )
    assert sent.status_code == 200, sent.text[:300]

    names, answers = hotel_names(), []
    deadline = time.monotonic() + REPLY_TIMEOUT_S
    while time.monotonic() < deadline:
        time.sleep(POLL_S)
        resp = http("GET", join_url(api, f"conversations/{conversation}/messages"), token=token)
        assert resp.status_code == 200, resp.text[:300]
        answers = replies(resp.json()["messages"], username)
        if any(hotels_named_in(a, names) for a in answers):
            return
    pytest.fail(f"no reply naming a hotel within {REPLY_TIMEOUT_S} s; replies: {answers}")
