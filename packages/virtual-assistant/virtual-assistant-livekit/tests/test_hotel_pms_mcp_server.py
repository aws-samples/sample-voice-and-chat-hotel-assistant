# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Tests for CognitoMCPServer, the LiveKit MCPServer with Cognito authentication.
"""

import inspect
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import httpx2
import pytest
from livekit.agents import mcp

from virtual_assistant_livekit.hotel_pms_mcp_server import CognitoMCPServer


def make_server(**kwargs) -> CognitoMCPServer:
    params = {
        "url": "https://mcp.example.com/mcp",
        "user_pool_id": "us-east-1_example",
        "client_id": "client-id",
        "client_secret": "client-secret",
        "region": "us-east-1",
        "server_name": "hotel-pms",
    }
    params.update(kwargs)
    return CognitoMCPServer(**params)


class TestCognitoMCPServer:
    def test_init_default_timeouts(self):
        server = make_server()
        assert server._read_timeout == 30
        assert server._timeout == 30
        assert server.headers == {}
        assert not server.initialized

    def test_init_custom_timeouts(self):
        server = make_server(timeout=10, client_session_timeout_seconds=60.0)
        assert server._read_timeout == 60.0
        assert server._timeout == 10

    def test_inheritance_from_mcp_server(self):
        assert isinstance(make_server(), mcp.MCPServer)

    def test_client_streams_signature_matches_abstract_method(self):
        assert len(inspect.signature(mcp.MCPServer.client_streams).parameters) == 1
        assert len(inspect.signature(CognitoMCPServer.client_streams).parameters) == 1

    def test_repr(self):
        assert repr(make_server()) == "CognitoMCPServer(server_name=hotel-pms, url=https://mcp.example.com/mcp)"

    async def test_access_token_is_cached(self):
        server = make_server()
        with patch("virtual_assistant_common.cognito_mcp.cognito_auth.CognitoAuth") as auth_class:
            auth_class.return_value._get_valid_token.return_value.access_token = "token-1"
            assert await server._get_access_token() == "token-1"
            assert await server._get_access_token() == "token-1"
        auth_class.assert_called_once_with(
            user_pool_id="us-east-1_example", client_id="client-id", client_secret="client-secret", region="us-east-1"
        )

    async def test_client_streams_sends_bearer_token_and_custom_headers(self):
        server = make_server(headers={"X-Custom": "1"})
        server._get_access_token = AsyncMock(return_value="token-1")
        calls = []

        @asynccontextmanager
        async def fake_streamable_http_client(url, *, http_client, terminate_on_close):
            assert not http_client.is_closed
            calls.append((url, http_client, terminate_on_close))
            yield ("read", "write")

        with patch(
            "virtual_assistant_livekit.hotel_pms_mcp_server.streamable_http_client", fake_streamable_http_client
        ):
            async with server.client_streams() as streams:
                assert streams == ("read", "write")

        [(url, http_client, terminate_on_close)] = calls
        assert url == "https://mcp.example.com/mcp"
        assert http_client.headers["Authorization"] == "Bearer token-1"
        assert http_client.headers["X-Custom"] == "1"
        assert http_client.timeout == httpx2.Timeout(30, read=300)
        assert terminate_on_close is False
        assert http_client.is_closed
        # The caller's headers are not modified
        assert server.headers == {"X-Custom": "1"}

    async def test_client_streams_propagates_token_errors(self):
        server = make_server()
        server._get_access_token = AsyncMock(side_effect=RuntimeError("no token"))
        with pytest.raises(RuntimeError, match="no token"):
            async with server.client_streams():
                pass
