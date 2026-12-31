# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Synthesized stacks shared by the template tests."""

import importlib.util
import json
import os
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

INFRA_DIR = Path(__file__).resolve().parent.parent


def _load_app_module():
    spec = importlib.util.spec_from_file_location("hotel_app", INFRA_DIR / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synth(branch: str | None, context: dict | None = None, env: cdk.Environment | None = None) -> dict:
    """Synthesize both stacks with BRANCH set to ``branch`` (None = unset) and return their templates."""
    saved = os.environ.get("BRANCH")
    cwd = os.getcwd()
    try:
        if branch is None:
            os.environ.pop("BRANCH", None)
        else:
            os.environ["BRANCH"] = branch
        # Stack code resolves asset paths such as ../hotel-pms-simulation/dist relative to packages/infra.
        os.chdir(INFRA_DIR)
        base_context = json.loads((INFRA_DIR / "cdk.json").read_text())["context"]
        app = cdk.App(context={**base_context, **(context or {})})
        pms, va = _load_app_module().create_stacks(app, env)
        return {
            "pms": (pms, Template.from_stack(pms)),
            "va": (va, Template.from_stack(va)),
        }
    finally:
        os.chdir(cwd)
        if saved is None:
            os.environ.pop("BRANCH", None)
        else:
            os.environ["BRANCH"] = saved


@pytest.fixture(scope="session")
def demo():
    return synth(None, {"owner": "fake-owner", "purpose": "fake-purpose"})


@pytest.fixture(scope="session")
def pr9001():
    return synth("pr-9001", {"owner": "fake-owner", "purpose": "fake-purpose"})
