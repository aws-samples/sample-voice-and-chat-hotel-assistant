# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Run cognito_mcp_client against a local MCP streamable HTTP server that rate limits the first request.
"""

import asyncio
import socket
import time
from unittest.mock import patch

import uvicorn
from mcp import ClientSession
from mcp.server.mcpserver import MCPServer
from starlette.responses import Response
from tenacity import wait_none

from virtual_assistant_common.cognito_mcp.cognito_auth import CognitoAuth, TokenInfo
from virtual_assistant_common.cognito_mcp.cognito_mcp_client import cognito_mcp_client
from virtual_assistant_common.http import RetryHTTPClient


async def test_bearer_token_retry_initialize_and_list_tools():
    mcp_server = MCPServer("test")

    @mcp_server.tool()
    def ping() -> str:
        return "pong"

    mcp_app = mcp_server.streamable_http_app(stateless_http=True)
    posts = []

    async def app(scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST":
            posts.append(dict(scope["headers"]).get(b"authorization"))
            if len(posts) == 1:
                return await Response(status_code=429)(scope, receive, send)
        await mcp_app(scope, receive, send)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    token = TokenInfo(access_token="token-1", expires_at=time.time() + 3600)
    try:
        with (
            patch.object(CognitoAuth, "_get_valid_token", return_value=token),
            patch(f"{RetryHTTPClient.__module__}.wait_random_exponential", lambda **_: wait_none()),
        ):
            async with asyncio.timeout(10):
                url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
                async with (
                    cognito_mcp_client(url, "us-east-1_test", "client-id", "client-secret") as (read, write),
                    ClientSession(read, write) as session,
                ):
                    await session.initialize()
                    tools = await session.list_tools()
    finally:
        server.should_exit = True
        await serving

    assert [tool.name for tool in tools.tools] == ["ping"]
    # The 429, its retry, the initialized notification and tools/list
    assert len(posts) >= 4
    assert set(posts) == {b"Bearer token-1"}
