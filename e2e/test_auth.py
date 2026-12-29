# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Every API refuses a call without a token, and answers one with a token (the positive control)."""

import uuid

import pytest

from hotel_e2e import http, join_url

REFUSED = {401, 403}

PMS_ROUTES = [
    ("GET", "hotels"),
    ("POST", "availability/check"),
    ("POST", "quotes/generate"),
    ("GET", "reservations"),
    ("POST", "reservations"),
    ("GET", "reservations/R-E2E"),
    ("PUT", "reservations/R-E2E"),
    ("POST", "reservations/R-E2E/checkout"),
    ("POST", "requests/housekeeping"),
]
MESSAGING_ROUTES = [
    ("POST", "messages"),
    ("PUT", "messages/m-e2e/status"),
    ("GET", f"conversations/{uuid.uuid4()}/messages"),
]
MCP_INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "e2e", "version": "1"}},
}


@pytest.mark.parametrize(("method", "path"), PMS_ROUTES, ids=[f"{m} {p}" for m, p in PMS_ROUTES])
def test_pms_api_refuses_a_call_without_a_token(pms_outputs, method, path):
    resp = http(method, join_url(pms_outputs["ApiEndpointUrl"], path), body={})
    assert resp.status_code in REFUSED, resp.text[:300]


@pytest.mark.parametrize(
    ("method", "path"), MESSAGING_ROUTES, ids=[f"{m} {p.split('/')[0]}" for m, p in MESSAGING_ROUTES]
)
def test_messaging_api_refuses_a_call_without_a_token(va_outputs, method, path):
    resp = http(method, join_url(va_outputs["MessagingApiUrl"], path), body={})
    assert resp.status_code in REFUSED, resp.text[:300]


def test_gateway_refuses_an_mcp_call_without_a_token(pms_outputs):
    resp = http("POST", pms_outputs["GatewayUrl"], body=MCP_INITIALIZE)
    assert resp.status_code in REFUSED, resp.text[:300]


def test_pms_api_answers_with_a_machine_token(pms_outputs, mcp_token):
    resp = http("GET", join_url(pms_outputs["ApiEndpointUrl"], "hotels"), token=mcp_token)
    assert resp.status_code == 200, resp.text[:300]


def test_messaging_api_answers_a_signed_in_user(va_outputs, chat_user):
    _, token = chat_user
    resp = http("GET", join_url(va_outputs["MessagingApiUrl"], f"conversations/{uuid.uuid4()}/messages"), token=token)
    assert resp.status_code == 200, resp.text[:300]
    assert resp.json()["messages"] == []
