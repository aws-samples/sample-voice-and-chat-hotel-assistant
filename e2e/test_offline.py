# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Checks of the helpers that need no deployment and no AWS credentials: `pytest e2e -m offline`."""

import re
import string
from types import SimpleNamespace

import pytest

from hotel_e2e import (
    fold,
    hotel_names,
    hotels_named_in,
    join_url,
    outputs_of,
    password,
    replies,
    stack_names,
    tool_json,
)

pytestmark = pytest.mark.offline


def test_stack_names_default_to_the_demo_stacks(monkeypatch):
    monkeypatch.delenv("HOTEL_PMS_STACK", raising=False)
    monkeypatch.delenv("VIRTUAL_ASSISTANT_STACK", raising=False)
    assert stack_names() == ("HotelPmsStack", "VirtualAssistantStack")


def test_stack_names_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("HOTEL_PMS_STACK", "pr-7-HotelPmsStack")
    monkeypatch.setenv("VIRTUAL_ASSISTANT_STACK", "pr-7-VirtualAssistantStack")
    assert stack_names() == ("pr-7-HotelPmsStack", "pr-7-VirtualAssistantStack")


def test_outputs_of_returns_the_outputs_by_key():
    resp = {"Stacks": [{"Outputs": [{"OutputKey": "A", "OutputValue": "1"}, {"OutputKey": "B", "OutputValue": "2"}]}]}
    assert outputs_of(resp, "s", ("A",)) == {"A": "1", "B": "2"}


def test_outputs_of_names_the_stack_and_the_missing_output():
    resp = {"Stacks": [{"Outputs": [{"OutputKey": "A", "OutputValue": "1"}]}]}
    with pytest.raises(RuntimeError, match="stack s has no output B"):
        outputs_of(resp, "s", ("A", "B"))


def test_outputs_of_a_stack_without_outputs():
    with pytest.raises(RuntimeError, match="no output A"):
        outputs_of({"Stacks": [{}]}, "s", ("A",))


def test_join_url_has_exactly_one_slash():
    assert join_url("https://x/prod/", "/hotels") == "https://x/prod/hotels"
    assert join_url("https://x/prod", "hotels") == "https://x/prod/hotels"


def test_fold_ignores_case_and_accents():
    assert fold("Grand PARAÍSO Résort") == "grand paraiso resort"


def test_hotel_names_reads_the_seed_data():
    names = hotel_names()
    assert "Grand Paraíso Resort & Spa" in names
    assert len(names) == len(set(names)) > 1


def test_a_hotel_name_matches_without_accents_or_case():
    names = ["Grand Paraíso Resort & Spa", "Paraíso Tulum Eco-Luxury Resort"]
    assert hotels_named_in("We have the GRAND PARAISO RESORT & SPA.", names) == ["Grand Paraíso Resort & Spa"]
    assert hotels_named_in("We have rooms.", names) == []


def _result(text, is_error=False):
    return SimpleNamespace(content=[SimpleNamespace(text=text)], is_error=is_error)


def test_tool_json_parses_the_first_text_block():
    assert tool_json(_result('{"hotels": []}')) == {"hotels": []}


@pytest.mark.parametrize(
    "result",
    [
        _result('{"error": true, "error_code": "NOT_FOUND"}'),
        _result("OpenAPIClientException - 400"),
        _result('{"a": 1}', is_error=True),
        SimpleNamespace(content=[], is_error=False),
    ],
    ids=["error body", "not json", "is_error", "empty"],
)
def test_tool_json_fails_on_a_failed_call(result):
    with pytest.raises(AssertionError):
        tool_json(result)


def test_replies_leave_out_the_users_own_messages():
    messages = [
        {"senderId": "e2e-u", "content": "hi"},
        {"senderId": "assistant", "content": "hello"},
        {"senderId": "assistant", "content": ""},
    ]
    assert replies(messages, "e2e-u") == ["hello"]


def test_password_meets_the_pool_policy():
    for _ in range(50):
        p = password()
        assert len(p) >= 8
        assert re.search("[a-z]", p) and re.search("[A-Z]", p) and re.search("[0-9]", p)
        assert any(c in "!#%+-=?" for c in p)
        assert all(c in string.ascii_letters + string.digits + "!#%+-=?" for c in p)
