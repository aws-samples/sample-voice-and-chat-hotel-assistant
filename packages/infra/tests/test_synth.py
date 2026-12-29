# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Smoke test: both stacks synthesize the way app.py builds them."""

import json
from pathlib import Path

import aws_cdk as cdk
from aws_cdk.assertions import Template

from stack.backend_stack import BackendStack
from stack.hotel_pms_stack import HotelPMSStack

INFRA_DIR = Path(__file__).resolve().parent.parent


def test_stacks_synthesize(monkeypatch):
    # Stack code resolves asset paths such as ../hotel-pms-simulation/dist relative to packages/infra.
    monkeypatch.chdir(INFRA_DIR)
    context = json.loads((INFRA_DIR / "cdk.json").read_text())["context"]
    app = cdk.App(context=context)

    hotel_pms_stack = HotelPMSStack(app, "HotelPmsStack")
    backend_stack = BackendStack(
        app,
        "VirtualAssistantStack",
        mcp_config_parameter=hotel_pms_stack.mcp_config_parameter.parameter_name,
        mcp_secrets=[hotel_pms_stack.mcp_credentials_secret],
    )
    backend_stack.add_dependency(hotel_pms_stack)

    for stack in (hotel_pms_stack, backend_stack):
        assert Template.from_stack(stack).find_resources("AWS::Lambda::Function"), stack.stack_name
