# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""The PMS through the AgentCore Gateway with a machine token: the tools are listed and a booking round-trips.

No model is called. The Gateway's response interceptor answers 200 to every call, so failures show up as
`"error": true` in the body, which tool_json turns into an assertion.
"""

import uuid
from datetime import date, timedelta

from hotel_e2e import PMS_TOOLS, TOOL_PREFIX, call_gateway, tool_json


def test_gateway_lists_the_pms_tools(pms_outputs, mcp_token):
    async def steps(session):
        return {t.name for t in (await session.list_tools()).tools}

    names = call_gateway(pms_outputs["GatewayUrl"], mcp_token, steps)
    missing = [t for t in PMS_TOOLS if TOOL_PREFIX + t not in names]
    assert not missing, f"missing {missing}; listed {sorted(names)}"


def test_book_a_room_and_read_it_back(pms_outputs, mcp_token):
    check_in = date.today() + timedelta(days=60)
    stay = {"check_in_date": check_in.isoformat(), "check_out_date": (check_in + timedelta(days=2)).isoformat()}
    email = f"e2e-{uuid.uuid4().hex[:12]}@example.com"

    async def steps(session):
        async def call(tool, **arguments):
            return tool_json(await session.call_tool(TOOL_PREFIX + tool, arguments))

        hotels = (await call("get_hotels"))["hotels"]
        assert hotels, "get_hotels returned no hotels"
        hotel_id = hotels[0]["hotel_id"]

        rooms = (await call("check_availability", hotel_id=hotel_id, guests=2, package_type="simple", **stay))[
            "available_room_types"
        ]
        assert rooms, f"no room types available at {hotel_id} for {stay}"

        quote = await call(
            "generate_quote",
            hotel_id=hotel_id,
            room_type_id=rooms[0]["room_type_id"],
            guests=2,
            package_type="simple",
            **stay,
        )
        created = await call(
            "create_reservation",
            quote_id=quote["quote_id"],
            guest_name="E2E Test Guest",
            guest_email=email,
            guest_phone="+1-555-999-0001",
        )
        read = await call("get_reservation", reservation_id=created["reservation_id"])
        return hotel_id, created, read

    hotel_id, created, read = call_gateway(pms_outputs["GatewayUrl"], mcp_token, steps)
    assert created["status"] == "confirmed"
    assert read["reservation_id"] == created["reservation_id"]
    assert read["guest_email"] == email
    assert read["hotel_id"] == hotel_id
