# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Helpers for the end-to-end tests. Everything above call_gateway is pure, and test_offline.py checks it."""

import asyncio
import csv
import json
import os
import pathlib
import secrets
import string
import time
import unicodedata

import httpx2
import requests
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

REPO = pathlib.Path(__file__).resolve().parents[1]
HOTELS_CSV = REPO / "hotel_data" / "hotel_pms_data" / "hotels.csv"

# Tools the PMS Gateway target must expose (the Gateway prefixes each with the target name).
PMS_TOOLS = ("get_hotels", "check_availability", "generate_quote", "create_reservation", "get_reservation")
TOOL_PREFIX = "HotelPMS___"
RETRY_STATUS = {429, 502, 503, 504}


def stack_names() -> tuple[str, str]:
    """The PMS and virtual assistant stack names: HOTEL_PMS_STACK and VIRTUAL_ASSISTANT_STACK, else the demo's."""
    return (
        os.environ.get("HOTEL_PMS_STACK") or "HotelPmsStack",
        os.environ.get("VIRTUAL_ASSISTANT_STACK") or "VirtualAssistantStack",
    )


def outputs_of(describe_stacks_response: dict, stack: str, required: tuple[str, ...]) -> dict:
    """The outputs of a DescribeStacks response as a dict; fails with the stack name when one is missing."""
    stacks = describe_stacks_response.get("Stacks") or []
    if not stacks:
        raise RuntimeError(f"stack {stack} not found")
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}
    missing = [k for k in required if not outputs.get(k)]
    if missing:
        raise RuntimeError(f"stack {stack} has no output {', '.join(missing)}")
    return outputs


def join_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def fold(text: str) -> str:
    """Lower case without accents, so 'Paraíso' matches 'Paraiso' and 'PARAÍSO'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def hotel_names(path: pathlib.Path = HOTELS_CSV) -> list[str]:
    with path.open(encoding="utf-8", newline="") as f:
        return [row["name"] for row in csv.DictReader(f) if row.get("name")]


def hotels_named_in(text: str, names: list[str]) -> list[str]:
    """The hotel names that appear in text, compared without case or accents."""
    folded = fold(text)
    return [n for n in names if fold(n) in folded]


def tool_json(result) -> dict:
    """The JSON body of an MCP tool result; raises with the text when the call failed or the body is not JSON."""
    texts = [c.text for c in (getattr(result, "content", None) or []) if getattr(c, "text", None)]
    if result.is_error or not texts:
        raise AssertionError(f"tool call failed: {texts or result}")
    try:
        body = json.loads(texts[0])
    except json.JSONDecodeError as e:
        raise AssertionError(f"tool result is not JSON: {texts[0][:500]}") from e
    if isinstance(body, dict) and body.get("error") is True:
        raise AssertionError(f"tool returned an error: {body}")
    return body


def replies(messages: list[dict], user: str) -> list[str]:
    """The content of messages in a conversation that the user did not send."""
    return [m.get("content") or "" for m in messages if m.get("senderId") != user and m.get("content")]


def password() -> str:
    """A random password that meets the default Cognito policy (lower, upper, digit, symbol)."""
    parts = [secrets.choice(s) for s in (string.ascii_lowercase, string.ascii_uppercase, string.digits, "!#%+-=?")]
    parts += [secrets.choice(string.ascii_letters + string.digits) for _ in range(28)]
    secrets.SystemRandom().shuffle(parts)
    return "".join(parts)


def call_gateway(gateway_url: str, token: str, steps):
    """Open one MCP session on the Gateway and run `await steps(session)` in it."""

    async def run():
        headers = {"Authorization": f"Bearer {token}"}
        async with (
            httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(30, read=300)) as http_client,
            streamable_http_client(gateway_url, http_client=http_client) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            return await steps(session)

    return asyncio.run(run())


def http(method: str, url: str, token: str | None = None, body: dict | None = None) -> requests.Response:
    """One HTTP call, retried with backoff on throttling and gateway errors."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for attempt in range(4):
        resp = requests.request(method, url, json=body, headers=headers, timeout=60)
        if resp.status_code not in RETRY_STATUS or attempt == 3:
            return resp
        time.sleep(5 * 2**attempt)
    raise AssertionError("unreachable")
