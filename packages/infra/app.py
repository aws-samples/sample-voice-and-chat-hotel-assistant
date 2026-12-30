#!/usr/bin/env python3
# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

# Smoke test of the branch environment workflows (not for merge).


import os

import aws_cdk as cdk
from cdk_nag import AwsSolutionsChecks

from stack import branch_env
from stack.backend_stack import BackendStack
from stack.hotel_pms_stack import HotelPMSStack


def create_stacks(app: cdk.App, env: cdk.Environment | None = None) -> tuple[HotelPMSStack, BackendStack]:
    # BRANCH=pr-<n> deploys a separate copy of both stacks (a branch environment). Unset, names are unchanged.
    prefix = branch_env.prefixed("")

    # Hotel PMS Stack - must be created first to provide MCP configuration
    hotel_pms_stack = HotelPMSStack(
        app,
        f"{prefix}HotelPmsStack",
        description="Simulated Hotel PMS (uksb-feodn73lrd)(tag:demomcp)",
        env=env,
    )

    # Virtual Assistant Backend Stack
    backend_stack = BackendStack(
        app,
        f"{prefix}VirtualAssistantStack",
        description="Speech and chat Virtual Assistant (uksb-feodn73lrd)(tag:app)",
        env=env,
        # Pass MCP configuration from HotelPmsStack
        mcp_config_parameter=hotel_pms_stack.mcp_config_parameter.parameter_name,
        mcp_secret_names=[hotel_pms_stack.mcp_credentials_secret_name],
    )

    # Ensure proper stack dependencies
    backend_stack.add_dependency(hotel_pms_stack)

    branch_env.apply_env_tags(app)
    if branch_env.is_branch_env():
        cdk.Aspects.of(app).add(branch_env.OwnedLogGroups())
    cdk.Aspects.of(app).add(AwsSolutionsChecks())
    return hotel_pms_stack, backend_stack


if __name__ == "__main__":
    app = cdk.App()
    create_stacks(
        app,
        cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=os.environ.get("CDK_DEFAULT_REGION")),
    )
    app.synth()
