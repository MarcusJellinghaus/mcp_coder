"""Tests for the verify.prompts helpers: prompt source."""

from mcp_coder.cli.commands.verify.prompts import _prompt_source


class TestPromptSource:
    """Tests for the _prompt_source helper."""

    def test_configured_path_returned(self) -> None:
        assert (
            _prompt_source("prompts/system.md", "shipped default")
            == "prompts/system.md"
        )

    def test_none_returns_default_label(self) -> None:
        assert _prompt_source(None, "shipped default") == "(shipped default)"
