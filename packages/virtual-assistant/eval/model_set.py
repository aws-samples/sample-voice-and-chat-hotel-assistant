# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The models the evaluation covers, with their Bedrock prices."""

import json
from pathlib import Path
from typing import NamedTuple


class Model(NamedTuple):
    label: str
    model_id: str
    input_price: float  # USD per 1M tokens
    output_price: float  # USD per 1M tokens


# The models the demo's picker offers (packages/demo/src/components/chatbot/ChatInput.tsx).
MODEL_SET = [
    Model("Amazon Nova Micro", "us.amazon.nova-micro-v1:0", 0.035, 0.14),
    Model("Claude Haiku 5.5", "global.anthropic.claude-haiku-5-5", 0.10, 0.50),
    Model("GPT-6 Luna", "global.openai.gpt-6-luna", 0.10, 0.50),
    Model("Amazon Nova 2 Lite", "global.amazon.nova-2-lite-v1:0", 0.30, 2.50),
    Model("GPT-6.1 Terra", "global.openai.gpt-6.1-terra", 1.00, 5.00),
    Model("Amazon Ergo 1.0", "global.amazon.ergo-1.0", 1.00, 3.00),
    Model("Grok 4.7", "global.xai.grok-4.7", 2.00, 6.00),
    Model("Claude Sonnet 5.6", "global.anthropic.claude-sonnet-5-6", 2.00, 10.00),
]
MODELS = [m.model_id for m in MODEL_SET]
# Amazon Ergo 1.0 runs only when --models names it, until the demo account has access to it.
DEFAULT_MODELS = [m for m in MODELS if m != "global.amazon.ergo-1.0"]


def calculate_cost(model_id: str, input_tokens: int, output_tokens: int) -> float:
    """Cost in USD."""
    model = next(m for m in MODEL_SET if m.model_id == model_id)
    return (input_tokens * model.input_price + output_tokens * model.output_price) / 1_000_000


def file_label(model_id: str) -> str:
    """The model's name in result file names."""
    return model_id.replace(":", "_").replace(".", "_")


def logged_model_id(log_file: Path) -> str:
    """The model of a <label>_conversations.json file, from the <label>.json results next to it."""
    results_file = log_file.with_name(log_file.name.replace("_conversations", ""))
    return json.loads(results_file.read_text())["model_id"]
