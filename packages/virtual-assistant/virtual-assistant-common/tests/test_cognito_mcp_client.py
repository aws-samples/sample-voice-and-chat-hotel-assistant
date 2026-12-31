# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Unit tests for cognito_mcp_client function.

This module tests the cognito_mcp_client function,
including client creation, authentication integration, and error handling.
"""

from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest

from virtual_assistant_common.cognito_mcp.cognito_mcp_client import cognito_mcp_client
from virtual_assistant_common.cognito_mcp.exceptions import (
    CognitoAuthError,
    CognitoMCPClientError,
)
from virtual_assistant_common.http import RetryHTTPClient

MODULE = "virtual_assistant_common.cognito_mcp.cognito_mcp_client"


class TestCognitoMcpClient:
    """Test cases for cognito_mcp_client function."""

    @pytest.fixture
    def mock_cognito_auth(self):
        """Mock CognitoAuth instance."""
        with patch("virtual_assistant_common.cognito_mcp.cognito_mcp_client.CognitoAuth") as mock_auth_class:
            mock_auth_instance = MagicMock(spec=httpx2.Auth)
            mock_auth_class.return_value = mock_auth_instance
            yield mock_auth_instance

    @pytest.fixture
    def transport(self):
        """Fake streamable_http_client that records the arguments it is entered with."""
        transport = SimpleNamespace(streams=(AsyncMock(), AsyncMock()), calls=[])

        @asynccontextmanager
        async def fake_streamable_http_client(url, *, http_client, terminate_on_close):
            assert not http_client.is_closed
            transport.calls.append(
                SimpleNamespace(url=url, http_client=http_client, terminate_on_close=terminate_on_close)
            )
            yield transport.streams

        with patch(f"{MODULE}.streamable_http_client", fake_streamable_http_client):
            yield transport

    @pytest.mark.asyncio
    async def test_successful_client_creation(self, mock_cognito_auth, transport):
        """Test successful creation of authenticated MCP client."""
        # Test parameters
        url = "https://api.example.com/mcp"
        user_pool_id = "us-east-1_test123"
        client_id = "test-client-id"
        client_secret = "test-client-secret"
        region = "us-east-1"

        async with cognito_mcp_client(
            url=url,
            user_pool_id=user_pool_id,
            client_id=client_id,
            client_secret=client_secret,
            region=region,
        ) as (read_stream, write_stream):
            # Verify CognitoAuth was created with correct parameters
            from virtual_assistant_common.cognito_mcp.cognito_mcp_client import CognitoAuth

            CognitoAuth.assert_called_once_with(
                user_pool_id=user_pool_id,
                client_id=client_id,
                client_secret=client_secret,
                region=region,
                timeout=30.0,
            )

            [call] = transport.calls
            assert call.url == url
            assert call.terminate_on_close is True
            assert isinstance(call.http_client, RetryHTTPClient)
            assert call.http_client.timeout == httpx2.Timeout(30, read=300)
            assert call.http_client.auth is mock_cognito_auth

            # Verify returned streams
            assert (read_stream, write_stream) == transport.streams

        assert call.http_client.is_closed

    @pytest.mark.asyncio
    async def test_client_creation_with_custom_parameters(self, mock_cognito_auth, transport):
        """Test client creation with custom parameters."""
        # Custom parameters
        url = "https://custom.example.com/mcp"
        user_pool_id = "us-west-2_custom123"
        client_id = "custom-client-id"
        client_secret = "custom-client-secret"
        region = "us-west-2"
        headers = {"X-Custom-Header": "test-value"}
        timeout = timedelta(seconds=45)
        sse_read_timeout = timedelta(minutes=10)
        terminate_on_close = False

        async with cognito_mcp_client(
            url=url,
            user_pool_id=user_pool_id,
            client_id=client_id,
            client_secret=client_secret,
            region=region,
            headers=headers,
            timeout=timeout,
            sse_read_timeout=sse_read_timeout,
            terminate_on_close=terminate_on_close,
        ):
            # Verify CognitoAuth was created with correct timeout
            from virtual_assistant_common.cognito_mcp.cognito_mcp_client import CognitoAuth

            CognitoAuth.assert_called_once_with(
                user_pool_id=user_pool_id,
                client_id=client_id,
                client_secret=client_secret,
                region=region,
                timeout=45.0,  # timedelta converted to float
            )

            [call] = transport.calls
            assert call.url == url
            assert call.terminate_on_close is False
            assert isinstance(call.http_client, RetryHTTPClient)
            assert call.http_client.headers["X-Custom-Header"] == "test-value"
            assert call.http_client.timeout == httpx2.Timeout(45, read=600)
            assert call.http_client.auth is mock_cognito_auth

        assert call.http_client.is_closed

    @pytest.mark.asyncio
    async def test_cognito_auth_error_propagation(self, transport):
        """Test that CognitoAuthError is propagated without modification."""
        # Mock CognitoAuth to raise CognitoAuthError
        auth_error = CognitoAuthError(
            "Authentication failed",
            user_pool_id="us-east-1_test123",
            client_id="test-client-id",
            region="us-east-1",
        )

        with patch("virtual_assistant_common.cognito_mcp.cognito_mcp_client.CognitoAuth") as mock_auth_class:
            mock_auth_class.side_effect = auth_error

            with pytest.raises(CognitoAuthError) as exc_info:
                cognito_mcp_client(
                    url="https://api.example.com/mcp",
                    user_pool_id="us-east-1_test123",
                    client_id="test-client-id",
                    client_secret="test-client-secret",
                )

            # Verify the exact same exception is raised
            assert exc_info.value is auth_error

    @pytest.mark.asyncio
    async def test_http_client_error_wrapping(self, mock_cognito_auth):
        """Test that HTTP client creation errors are wrapped in CognitoMCPClientError."""
        # Mock create_retry_http_client to raise an exception
        original_error = ValueError("Connection failed")

        with patch("virtual_assistant_common.cognito_mcp.cognito_mcp_client.create_retry_http_client") as mock_create:
            mock_create.side_effect = original_error

            with pytest.raises(CognitoMCPClientError) as exc_info:
                cognito_mcp_client(
                    url="https://api.example.com/mcp",
                    user_pool_id="us-east-1_test123",
                    client_id="test-client-id",
                    client_secret="test-client-secret",
                    region="us-east-1",
                )

            # Verify error details
            error = exc_info.value
            assert "Failed to create authenticated MCP client" in str(error)
            assert error.url == "https://api.example.com/mcp"
            assert error.user_pool_id == "us-east-1_test123"
            assert error.client_id == "test-client-id"
            assert error.region == "us-east-1"
            assert error.__cause__ is original_error

    @pytest.mark.asyncio
    async def test_transport_is_opened_only_on_enter(self, mock_cognito_auth, transport):
        """Test that streamable_http_client is not called until the context is entered."""
        context = cognito_mcp_client(
            url="https://api.example.com/mcp",
            user_pool_id="us-east-1_test123",
            client_id="test-client-id",
            client_secret="test-client-secret",
        )
        assert not transport.calls

        async with context:
            assert len(transport.calls) == 1

    def test_timeout_parameter_conversion(self, mock_cognito_auth, transport):
        """Test that timedelta timeout is properly converted to float for CognitoAuth."""
        timeout = timedelta(seconds=60)

        cognito_mcp_client(
            url="https://api.example.com/mcp",
            user_pool_id="us-east-1_test123",
            client_id="test-client-id",
            client_secret="test-client-secret",
            timeout=timeout,
        )

        # Verify CognitoAuth received float timeout
        from virtual_assistant_common.cognito_mcp.cognito_mcp_client import CognitoAuth

        CognitoAuth.assert_called_once()
        call_args = CognitoAuth.call_args
        assert call_args.kwargs["timeout"] == 60.0

    @pytest.mark.asyncio
    async def test_default_parameters(self, mock_cognito_auth, transport):
        """Test that default parameters are applied correctly."""
        async with cognito_mcp_client(
            url="https://api.example.com/mcp",
            user_pool_id="us-east-1_test123",
            client_id="test-client-id",
            client_secret="test-client-secret",
        ):
            pass

        # Verify CognitoAuth defaults
        from virtual_assistant_common.cognito_mcp.cognito_mcp_client import CognitoAuth

        CognitoAuth.assert_called_once_with(
            user_pool_id="us-east-1_test123",
            client_id="test-client-id",
            client_secret="test-client-secret",
            region="us-east-1",  # default
            timeout=30.0,  # default converted to float
        )

        [call] = transport.calls
        assert call.url == "https://api.example.com/mcp"
        assert call.terminate_on_close is True  # default
        assert isinstance(call.http_client, RetryHTTPClient)
        assert call.http_client.timeout == httpx2.Timeout(30, read=300)  # defaults
        assert call.http_client.auth is mock_cognito_auth

    def test_general_exception_wrapping(self, mock_cognito_auth):
        """Test that general exceptions are wrapped in CognitoMCPClientError."""
        # Mock CognitoAuth to raise a general exception
        original_error = RuntimeError("Unexpected error")

        with patch("virtual_assistant_common.cognito_mcp.cognito_mcp_client.CognitoAuth") as mock_auth_class:
            mock_auth_class.side_effect = original_error

            with pytest.raises(CognitoMCPClientError) as exc_info:
                cognito_mcp_client(
                    url="https://api.example.com/mcp",
                    user_pool_id="us-east-1_test123",
                    client_id="test-client-id",
                    client_secret="test-client-secret",
                )

            # Verify error details
            error = exc_info.value
            assert "Failed to create authenticated MCP client" in str(error)
            assert error.__cause__ is original_error
