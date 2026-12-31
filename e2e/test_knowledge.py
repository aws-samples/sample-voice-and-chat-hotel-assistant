# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Knowledge base end to end: chat answers with a fact that is only in one hotel's documents.

The chef is named in hotel_data/hotel-knowledge-base/paraiso-los-cabos/gastronomia.md and not in the PMS data, so a
pass means the answer came through the MCP server's knowledge base tool.
"""

import time
import uuid

import pytest

from hotel_e2e import fold, http, join_url, replies

REPLY_TIMEOUT_S = 120
POLL_S = 5
QUESTION = "Hola, ¿quién es el chef del restaurante Desierto en el hotel Paraíso Los Cabos?"
CHEF = "olvera"


@pytest.mark.model
def test_the_assistant_answers_from_the_hotel_documents(va_outputs, chat_user, assistant_id):
    username, token = chat_user
    conversation = str(uuid.uuid4())
    api = va_outputs["MessagingApiUrl"]

    sent = http(
        "POST",
        join_url(api, "messages"),
        token=token,
        body={"recipientId": assistant_id, "content": QUESTION, "conversationId": conversation},
    )
    assert sent.status_code == 201, sent.text[:300]

    answers = []
    deadline = time.monotonic() + REPLY_TIMEOUT_S
    while time.monotonic() < deadline:
        time.sleep(POLL_S)
        resp = http("GET", join_url(api, f"conversations/{conversation}/messages"), token=token)
        assert resp.status_code == 200, resp.text[:300]
        answers = replies(resp.json()["messages"], username)
        if any(CHEF in fold(a) for a in answers):
            return
    pytest.fail(f"no reply naming chef {CHEF!r} within {REPLY_TIMEOUT_S} s; replies: {answers}")
