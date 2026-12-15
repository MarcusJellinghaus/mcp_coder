#!/usr/bin/env python3
"""Tests for the verify command: CLI wiring, PROMPTS and GitHub token rows, CONFIG grouping."""

import argparse
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.formatting import _looks_like_key
from mcp_coder.cli.main import main
from tests.cli.commands.verify.conftest import (
    _expected_value_column,
    _format_row,
    fake_probes,
    run_verify,
)


class TestVerifyCommandIntegration:
    """Test the verify command CLI integration."""

    @patch("mcp_coder.cli.commands.verify.execute_verify")
    @patch("sys.argv", ["mcp-coder", "verify"])
    def test_verify_command_calls_verification_function(
        self, mock_verify: MagicMock
    ) -> None:
        """Test that the verify CLI command calls the verification function."""
        mock_verify.return_value = 0  # Success

        result = main()

        assert result == 0
        mock_verify.assert_called_once()

        # Check that the function was called with proper arguments
        call_args = mock_verify.call_args[0][0]  # First positional argument (args)
        assert isinstance(call_args, argparse.Namespace)

    @patch("mcp_coder.cli.commands.verify.execute_verify")
    @patch("sys.argv", ["mcp-coder", "verify"])
    def test_verify_command_propagates_return_code(
        self, mock_verify: MagicMock
    ) -> None:
        """Test that the verify CLI command propagates the return code from verification."""
        mock_verify.return_value = 1  # Error

        result = main()

        assert result == 1
        mock_verify.assert_called_once()


# ── Prompt section tests ────────────────────────────────────────────


def _write_prompts_table(project_dir: Path, **keys: str) -> None:
    """Write a ``[tool.mcp-coder.prompts]`` table into *project_dir*/pyproject.toml.

    Every key whose value names a file path gets that file created, so the
    prompt resolves for real.
    """
    lines = ["[tool.mcp-coder.prompts]"]
    for key, value in keys.items():
        lines.append(f'{key} = "{value}"')
        if key != "claude-system-prompt-mode":
            prompt_file = project_dir / value
            prompt_file.parent.mkdir(parents=True, exist_ok=True)
            prompt_file.write_text(f"{key} content", encoding="utf-8")
    (project_dir / "pyproject.toml").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


class TestVerifyShowsPromptSection:
    """Tests for the PROMPTS section in verify output."""

    def test_verify_shows_prompt_section_defaults(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When no custom config, shows '(shipped default)'."""
        run_verify(fake_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert "=== PROMPTS ===" in output
        assert "(shipped default)" in output
        assert "append" in output

    def test_verify_shows_custom_prompt_paths(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When custom config is provided, shows the configured paths."""
        _write_prompts_table(
            tmp_path,
            **{
                "system-prompt": "prompts/system.md",
                "project-prompt": "prompts/project.md",
                "claude-system-prompt-mode": "replace",
            },
        )
        run_verify(fake_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert "prompts/system.md" in output
        assert "prompts/project.md" in output
        assert "replace" in output

    def test_verify_shows_redundancy_warning(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When project prompt is CLAUDE.md and provider is claude, show redundancy warning."""
        _write_prompts_table(tmp_path, **{"project-prompt": ".claude/CLAUDE.md"})
        run_verify(fake_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert "Redundancy" in output
        assert "CLAUDE.md" in output


class TestVerifyGithubTokenSource:
    """Tests for the token_source second-line rendering in the GITHUB section."""

    @staticmethod
    def _github_payload(token_source: str) -> dict[str, Any]:
        return {
            "token_configured": {
                "ok": True,
                "value": "configured (scopes: repo, workflow)",
                "token_source": token_source,
            },
            "overall_ok": True,
        }

    def test_token_source_env_renders_second_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """token_source='env' renders 'from GITHUB_TOKEN env var' at value column."""
        probes = fake_probes(
            verify_github=MagicMock(return_value=self._github_payload("env"))
        )
        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        expected_line = f"{' ' * _expected_value_column()}from GITHUB_TOKEN env var"
        assert expected_line in output.splitlines()
        assert "configured (scopes: repo, workflow)" in output

    def test_token_source_config_renders_second_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """token_source='config' renders 'from ~/.mcp_coder/config.toml' (literal tilde)."""
        probes = fake_probes(
            verify_github=MagicMock(return_value=self._github_payload("config"))
        )
        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        expected_line = f"{' ' * _expected_value_column()}from ~/.mcp_coder/config.toml"
        assert expected_line in output.splitlines()
        assert "configured (scopes: repo, workflow)" in output


class TestLooksLikeKey:
    """Tests for the _looks_like_key helper."""

    def test_simple_identifier_matches(self) -> None:
        assert _looks_like_key("token") is True

    def test_underscores_and_digits_match(self) -> None:
        assert _looks_like_key("cache_refresh_minutes") is True
        assert _looks_like_key("server_url") is True
        assert _looks_like_key("_private") is True
        assert _looks_like_key("x2") is True

    def test_starts_with_digit_fails(self) -> None:
        assert _looks_like_key("6") is False
        assert _looks_like_key("123abc") is False

    def test_starts_with_bracket_fails(self) -> None:
        assert _looks_like_key("[OK]") is False
        assert _looks_like_key("[ERR]") is False

    def test_python_keyword_fails(self) -> None:
        # "not configured" should not be rendered as a key column
        assert _looks_like_key("not") is False

    def test_empty_fails(self) -> None:
        assert _looks_like_key("") is False

    def test_contains_space_or_dash_fails(self) -> None:
        # partition returns the first token; but defensively ensure dashes fail
        assert _looks_like_key("server-url") is False


def _run_verify_with_entries(
    entries: list[dict[str, str]],
    project_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> str:
    """Run verify with CONFIG *entries* in *project_dir*; return captured stdout."""
    probes = fake_probes(
        verify_config=MagicMock(return_value={"entries": entries, "has_error": False})
    )
    run_verify(probes, project_dir=str(project_dir))
    return capsys.readouterr().out


def _config_block(output: str) -> list[str]:
    """Return the lines between '=== CONFIG' and the next header or EOF."""
    lines = output.splitlines()
    start = next(i for i, line in enumerate(lines) if "=== CONFIG" in line)
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("=== "):
            end = i
            break
    return lines[start:end]


class TestConfigGrouping:
    """Tests for TOML-style [section] grouping in the CONFIG section."""

    def _entries(self) -> list[dict[str, str]]:
        return [
            {"label": "Config file", "status": "ok", "value": "/path/config.toml"},
            {
                "label": "[github]",
                "status": "ok",
                "value": "token configured (config.toml)",
            },
            {
                "label": "[github]",
                "status": "ok",
                "value": "test_repo_url configured (config.toml)",
            },
            {
                "label": "[jenkins]",
                "status": "ok",
                "value": "server_url configured (config.toml)",
            },
        ]

    def test_section_header_emitted_once(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Each [section] header appears only once per group."""
        out = _run_verify_with_entries(self._entries(), tmp_path, capsys)
        block = "\n".join(_config_block(out))
        assert block.count("[github]") == 1
        assert block.count("[jenkins]") == 1

    def test_items_indented_under_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Items appear indented (4 spaces) under their section header."""
        out = _run_verify_with_entries(self._entries(), tmp_path, capsys)
        lines = _config_block(out)
        assert any(line.startswith("    token") for line in lines)
        assert any(line.startswith("    test_repo_url") for line in lines)
        assert any(line.startswith("    server_url") for line in lines)

    def test_blank_line_between_sections(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A blank line appears between the [github] group and [jenkins] group."""
        out = _run_verify_with_entries(self._entries(), tmp_path, capsys)
        lines = _config_block(out)
        jenkins_idx = next(i for i, line in enumerate(lines) if "[jenkins]" in line)
        # Line immediately before "  [jenkins]" must be empty
        assert lines[jenkins_idx - 1] == ""

    def test_key_extracted_from_value(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Key is extracted (no '... configured (config.toml)' after the key column)."""
        out = _run_verify_with_entries(self._entries(), tmp_path, capsys)
        lines = _config_block(out)
        token_line = next(line for line in lines if line.startswith("    token"))
        # Migrated to _format_row("token", "[OK]", "configured (config.toml)", indent=4)
        assert (
            _format_row("token", "[OK]", "configured (config.toml)", indent=4)
            in token_line
        )

    def test_config_file_row_outside_groups(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The 'Config file' row appears as a top-level row, not under a [...] header."""
        out = _run_verify_with_entries(self._entries(), tmp_path, capsys)
        lines = _config_block(out)
        config_idx = next(i for i, line in enumerate(lines) if "Config file" in line)
        github_idx = next(i for i, line in enumerate(lines) if "[github]" in line)
        assert config_idx < github_idx
        # Config file row is 2-space indented (top-level), not 4-space (group item)
        assert lines[config_idx].startswith("  Config file")
        assert not lines[config_idx].startswith("    ")

    def test_info_entry_renders_without_key_split(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """[mcp] + 'not configured' renders as indented line, no nonsensical key split."""
        entries = [
            {"label": "[mcp]", "status": "warning", "value": "not configured"},
        ]
        out = _run_verify_with_entries(entries, tmp_path, capsys)
        block = "\n".join(_config_block(out))
        # Header present once, then an indented line containing the full "not configured"
        assert "[mcp]" in block
        # No split like "not                [WARN] configured"
        assert "not                " not in block
        # "not configured" must still appear together on the indented line
        lines = _config_block(out)
        assert any(
            "not configured" in line and line.startswith("    ") for line in lines
        )

    def test_summary_entry_with_status_prefix_renders_plain(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """[coordinator] + '6 repos configured' renders as a single indented row.

        The real producer in ``user_config.verify_coordinator_config`` emits
        ``value = "6 repos configured"`` (no ``[OK]`` prefix); the renderer
        prepends the ``[OK]`` status symbol itself. The fixture mirrors that
        contract so the assertion proves the rendered line has exactly one
        ``[OK]`` (not a doubled prefix).
        """
        entries = [
            {
                "label": "[coordinator]",
                "status": "ok",
                "value": "6 repos configured",
            },
        ]
        out = _run_verify_with_entries(entries, tmp_path, capsys)
        lines = _config_block(out)
        # Must contain the exact label-less row rendered by _format_row
        assert _format_row("", "[OK]", "6 repos configured", indent=4) in lines
        # Must not be rendered as a key/value split (no "[OK]" in the key column)
        assert not any(
            line.startswith("    [OK]") and "[OK]" in line[8:] for line in lines
        )
        # Must not double the [OK] prefix
        assert not any("[OK] [OK]" in line for line in lines)
