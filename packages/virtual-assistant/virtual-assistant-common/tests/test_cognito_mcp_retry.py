# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Test retry logic for Cognito MCP client.
"""

from contextlib import asynccontextmanager
from unittest.mock import MagicMock, patch

import httpx2
import pytest

from virtual_assistant_common.cognito_mcp.cognito_mcp_client import cognito_mcp_client
from virtual_assistant_common.http import RetryHTTPClient, create_retry_http_client

MODULE = "virtual_assistant_common.cognito_mcp.cognito_mcp_client"


class TestRetryLogic:
    """Test retry logic for rate limiting and server errors."""

    def test_create_retry_http_client(self):
        """Test that RetryHTTPClient can be created."""
        client = create_retry_http_client()
        assert isinstance(client, RetryHTTPClient)
        assert isinstance(client, httpx2.AsyncClient)

    def test_create_retry_http_client_with_auth(self):
        """Test that RetryHTTPClient can be created with auth."""
        auth = httpx2.BasicAuth("user", "pass")
        client = create_retry_http_client(auth=auth)
        assert isinstance(client, RetryHTTPClient)
        assert client.auth == auth

    def test_create_retry_http_client_with_headers(self):
        """Test that RetryHTTPClient can be created with headers."""
        headers = {"Authorization": "Bearer token"}
        client = create_retry_http_client(headers=headers)
        assert isinstance(client, RetryHTTPClient)
        assert client.headers["Authorization"] == "Bearer token"

    @pytest.mark.asyncio
    async def test_cognito_mcp_client_uses_retry_client(self):
        """Test that cognito_mcp_client hands a RetryHTTPClient to the transport."""
        clients = []

        @asynccontextmanager
        async def fake_streamable_http_client(url, *, http_client, terminate_on_close):
            clients.append(http_client)
            yield ("read", "write")

        with (
            patch("virtual_assistant_common.cognito_mcp.cognito_mcp_client.CognitoAuth") as mock_auth,
            patch(f"{MODULE}.streamable_http_client", fake_streamable_http_client),
        ):
            mock_auth.return_value = MagicMock(spec=httpx2.Auth)

            async with cognito_mcp_client(
                url="https://test.example.com",
                user_pool_id="test-pool",
                client_id="test-client",
                client_secret="test-secret",
            ):
                [retry_client] = clients
                assert isinstance(retry_client, RetryHTTPClient)
                assert not retry_client.is_closed

        assert retry_client.is_closed

    @pytest.mark.asyncio
    async def test_retry_http_client_429_handling(self):
        """Test that RetryHTTPClient properly handles 429 responses."""
        # Create a mock response that returns 429
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {"Retry-After": "1"}
        mock_response.raise_for_status.side_effect = httpx2.HTTPStatusError(
            "Too Many Requests", request=MagicMock(), response=mock_response
        )

        # Create RetryHTTPClient and mock the parent request method
        client = RetryHTTPClient()

        with patch.object(httpx2.AsyncClient, "request", return_value=mock_response) as mock_request:
            # The request should raise HTTPStatusError due to 429, which will trigger retry
            with pytest.raises(httpx2.HTTPStatusError):
                await client.request("POST", "https://example.com/test")

            # Verify the parent request was called
            mock_request.assert_called()

    @pytest.mark.asyncio
    async def test_retry_http_client_success_response(self):
        """Test that RetryHTTPClient passes through successful responses."""
        # Create a mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}

        # Create RetryHTTPClient and mock the parent request method
        client = RetryHTTPClient()

        with patch.object(httpx2.AsyncClient, "request", return_value=mock_response) as mock_request:
            result = await client.request("GET", "https://example.com/test")

            # Should return the response without raising
            assert result == mock_response
            mock_request.assert_called_once()
