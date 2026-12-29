# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Unit tests for the prewarm function.

prewarm loads the voice system prompt from the MCP prompt server through
PromptLoader and stores it in the process userdata for the entrypoint.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from virtual_assistant_common.mcp import AssistantType


class TestPrewarmFunction:
    """Test prewarm function behavior."""

    def test_prewarm_success(self):
        """prewarm stores the voice prompt loaded through PromptLoader."""
        from virtual_assistant_livekit.agent import prewarm

        mock_proc = MagicMock()
        mock_proc.userdata = {}

        with (
            patch("virtual_assistant_livekit.agent.MCPConfigManager") as mock_config_manager_class,
            patch("virtual_assistant_livekit.agent.PromptLoader") as mock_prompt_loader_class,
        ):
            mock_prompt_loader_class.return_value.load_prompt = AsyncMock(return_value="Voice instructions")

            prewarm(mock_proc)

        mock_prompt_loader_class.assert_called_once_with(mock_config_manager_class.return_value)
        mock_prompt_loader_class.return_value.load_prompt.assert_awaited_once_with(AssistantType.VOICE)
        assert mock_proc.userdata["instructions"] == "Voice instructions"

    def test_prewarm_config_failure_propagates(self):
        """prewarm raises when the MCP configuration cannot be loaded, and stores nothing."""
        from virtual_assistant_livekit.agent import prewarm

        mock_proc = MagicMock()
        mock_proc.userdata = {}

        with (
            patch("virtual_assistant_livekit.agent.MCPConfigManager", side_effect=ValueError("no config")),
            pytest.raises(ValueError, match="no config"),
        ):
            prewarm(mock_proc)

        assert "instructions" not in mock_proc.userdata

    def test_prewarm_prompt_failure_propagates(self):
        """prewarm raises when PromptLoader fails, and stores nothing."""
        from virtual_assistant_livekit.agent import prewarm

        mock_proc = MagicMock()
        mock_proc.userdata = {}

        with (
            patch("virtual_assistant_livekit.agent.MCPConfigManager"),
            patch("virtual_assistant_livekit.agent.PromptLoader") as mock_prompt_loader_class,
        ):
            mock_prompt_loader_class.return_value.load_prompt = AsyncMock(side_effect=RuntimeError("prompt failed"))
            with pytest.raises(RuntimeError, match="prompt failed"):
                prewarm(mock_proc)

        assert "instructions" not in mock_proc.userdata
