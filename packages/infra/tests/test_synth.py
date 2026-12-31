# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Synth tests: both stacks build the way app.py builds them, with and without the voice agent."""

import json
from pathlib import Path

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from stack.backend_stack import BackendStack
from stack.hotel_pms_stack import HotelPMSStack

INFRA_DIR = Path(__file__).resolve().parent.parent


def synth(monkeypatch, **extra_context):
    # Stack code resolves asset paths such as ../hotel-pms-simulation/dist relative to packages/infra.
    monkeypatch.chdir(INFRA_DIR)
    context = json.loads((INFRA_DIR / "cdk.json").read_text())["context"]
    app = cdk.App(context={**context, **extra_context})

    hotel_pms_stack = HotelPMSStack(app, "HotelPmsStack")
    backend_stack = BackendStack(
        app,
        "VirtualAssistantStack",
        mcp_config_parameter=hotel_pms_stack.mcp_config_parameter.parameter_name,
        mcp_secrets=[hotel_pms_stack.mcp_credentials_secret],
    )
    backend_stack.add_dependency(hotel_pms_stack)

    return hotel_pms_stack, backend_stack


def test_stacks_synthesize(monkeypatch):
    for stack in synth(monkeypatch):
        assert Template.from_stack(stack).find_resources("AWS::Lambda::Function"), stack.stack_name


def test_livekit_task_can_invoke_nova_sonic_2_5(monkeypatch):
    model = "amazon.nova-2-5-sonic"
    _, backend_stack = synth(monkeypatch, livekit_secret_name="fake-livekit-secret")
    template = Template.from_stack(backend_stack)

    environment = Match.array_with([{"Name": "BEDROCK_MODEL_ID", "Value": model}])
    template.has_resource_properties(
        "AWS::ECS::TaskDefinition",
        {"ContainerDefinitions": Match.array_with([Match.object_like({"Environment": environment})])},
    )
    task_policies = [
        json.dumps(policy)
        for name, policy in template.find_resources("AWS::IAM::Policy").items()
        if name.startswith("LiveKitECS") and "TaskRole" in name
    ]
    assert any("bedrock:InvokeModel" in p and f"foundation-model/{model}" in p for p in task_policies), task_policies
