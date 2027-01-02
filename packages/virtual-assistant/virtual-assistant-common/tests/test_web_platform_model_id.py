# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""A reply's model ID goes into the POST /messages body."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from virtual_assistant_common.platforms.web import WebMessaging


@pytest.mark.asyncio
@pytest.mark.parametrize("model_id", ["global.xai.grok-4.7", None])
async def test_send_response_posts_the_model_id(model_id, monkeypatch):
    monkeypatch.setenv("MESSAGING_API_ENDPOINT", "https://api.example.com")
    platform = WebMessaging()
    http = AsyncMock()
    http.post.return_value = MagicMock()
    http.post.return_value.json.return_value = {"messageId": "reply"}

    with (
        patch.object(platform.messaging_client, "_get_client", return_value=http),
        patch.object(platform.messaging_client, "_get_auth_headers", return_value={}),
    ):
        response = await platform.send_response("user#hotel-assistant", "Hello", model_id=model_id)

    assert response.success, response.error
    assert http.post.call_args.kwargs["json"]["modelId"] == model_id
