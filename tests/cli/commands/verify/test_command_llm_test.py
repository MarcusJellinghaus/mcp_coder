"""Tests for the ``=== LLM TEST`` section of ``mcp-coder verify``.

The section holds the MCP edit smoke test, the test prompt, the tools-exposed
rows and the ``--debug`` hint, and streams before the test prompt runs.
"""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes

from .conftest import _minimal_llm_response, fake_probes, run_verify

_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _probes(tmp_path: Path, **overrides: Any) -> VerifyProbes:
    """Fake probes with a real ``.mcp.json`` in *tmp_path*."""
    mcp_json = tmp_path / ".mcp.json"
    mcp_json.write_text(_MCP_JSON, encoding="utf-8")
    defaults: dict[str, Any] = {
        "resolve_mcp_config_path": MagicMock(return_value=str(mcp_json))
    }
    return fake_probes(**{**defaults, **overrides})


def _section_lines(output: str, start: str, end: str) -> list[str]:
    """Return the lines strictly between the *start* and *end* section headers."""
    lines = output.splitlines()
    start_idx = next(i for i, line in enumerate(lines) if line.startswith(start))
    end_idx = next(i for i, line in enumerate(lines) if line.startswith(end))
    assert start_idx < end_idx
    return lines[start_idx + 1 : end_idx]


def test_llm_test_section_holds_smoke_and_prompt_rows(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Smoke test, test prompt and tools-exposed rows sit inside LLM TEST."""
    run_verify(_probes(tmp_path), project_dir=str(tmp_path))
    output = capsys.readouterr().out

    assert "=== LLM TEST" in output
    section = "\n".join(_section_lines(output, "=== LLM TEST", "=== MLFLOW"))
    assert "MCP edit smoke test" in section
    assert "Test prompt" in section
    assert "Tools exposed to model" in section


def test_llm_test_section_without_mcp_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without ``.mcp.json`` the section opens before the test prompt alone."""
    run_verify(fake_probes(), project_dir=str(tmp_path))
    output = capsys.readouterr().out

    assert "=== LLM TEST" in output
    section = _section_lines(output, "=== LLM TEST", "=== MLFLOW")
    assert section[0].lstrip().startswith("Test prompt")
    assert "MCP edit smoke test" not in output


def test_debug_line_inside_llm_test(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed test prompt keeps its FAILED row and ``--debug`` hint in LLM TEST."""
    probes = _probes(tmp_path, prompt_llm=MagicMock(side_effect=RuntimeError("x")))
    run_verify(probes, project_dir=str(tmp_path))
    output = capsys.readouterr().out

    section = _section_lines(output, "=== LLM TEST", "=== MLFLOW")
    prompt_row = next(line for line in section if "Test prompt" in line)
    assert "FAILED" in prompt_row
    assert any("Run with --debug for detailed diagnostics." in line for line in section)


def test_sections_stream_before_test_prompt(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Earlier sections and the LLM TEST header are printed before the prompt runs."""
    seen: list[str] = []

    def _prompt(*_a: Any, **_k: Any) -> dict[str, Any]:
        seen.append(capsys.readouterr().out)
        return _minimal_llm_response()

    probes = _probes(tmp_path, prompt_llm=MagicMock(side_effect=_prompt))
    run_verify(probes, project_dir=str(tmp_path))

    assert len(seen) == 1
    before = seen[0]
    assert "=== CONFIG" in before
    assert "=== GITHUB" in before
    assert "=== LLM PROVIDER" in before
    assert "=== MCP CONFIG" in before
    assert ".mcp.json" in before
    assert "=== LLM TEST" in before
    assert "=== MLFLOW" not in before


_SETTINGS_NAME = "verify-settings.json"


def _write_env(path: Path, env: dict[str, str]) -> Path:
    """Write a Claude settings file with *env* as its ``env`` block."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"env": env}), encoding="utf-8")
    return path


def _claude_settings_rows(output: str) -> list[str]:
    """Return the ``Claude settings`` rows of the output."""
    return [line for line in output.splitlines() if "Claude settings" in line]


def _mock(probe: Any) -> MagicMock:
    """The fake behind *probe*, typed for mock assertions."""
    assert isinstance(probe, MagicMock)
    return probe


class TestClaudeSettingsGate:
    """PROJECT reports Claude settings overrides; Claude provider skips LLM TEST."""

    @staticmethod
    def _langchain(**overrides: Any) -> VerifyProbes:
        """Fake probes on the langchain provider."""
        return fake_probes(
            resolve_llm_method=MagicMock(return_value=("langchain", "default")),
            **overrides,
        )

    def _run(
        self,
        probes: VerifyProbes,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> tuple[int, str]:
        code = run_verify(probes, project_dir=str(tmp_path))
        return code, capsys.readouterr().out

    def test_clean_settings_runs_llm_test(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_env(tmp_path / ".claude" / "settings.json", {"FOO": "bar"})
        probes = fake_probes()
        code, output = self._run(probes, tmp_path, capsys)

        assert _claude_settings_rows(output) == []
        assert "=== LLM TEST" in output
        _mock(probes.prompt_llm).assert_called_once()
        assert code == 0

    def test_claude_project_override_skips_llm_test(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_env(tmp_path / ".claude" / "settings.json", {"VIRTUAL_ENV": "x"})
        probes = _probes(tmp_path)
        code, output = self._run(probes, tmp_path, capsys)

        rows = _claude_settings_rows(output)
        assert len(rows) == 1
        assert "[ERR]" in rows[0]
        assert ".claude" in rows[0] and "settings.json" in rows[0]
        assert "VIRTUAL_ENV" in rows[0]
        assert "=== LLM TEST" not in output
        _mock(probes.prompt_llm).assert_not_called()
        _mock(probes.mcp_edit_smoke).assert_not_called()
        assert code == 1

    def test_claude_settings_file_override_skips_llm_test(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        settings = _write_env(tmp_path / _SETTINGS_NAME, {"MCP_CODER_VENV_DIR": "x"})
        probes = fake_probes(
            resolve_claude_settings_path=MagicMock(return_value=str(settings))
        )
        code, output = self._run(probes, tmp_path, capsys)

        rows = _claude_settings_rows(output)
        assert len(rows) == 1
        assert "[ERR]" in rows[0]
        assert _SETTINGS_NAME in rows[0] and "MCP_CODER_VENV_DIR" in rows[0]
        assert "=== LLM TEST" not in output
        _mock(probes.prompt_llm).assert_not_called()
        assert code == 1

    def test_langchain_project_override_still_runs_llm_test(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_env(tmp_path / ".claude" / "settings.json", {"VIRTUAL_ENV": "x"})
        probes = self._langchain()
        code, output = self._run(probes, tmp_path, capsys)

        rows = _claude_settings_rows(output)
        assert len(rows) == 1
        assert "[ERR]" in rows[0] and "VIRTUAL_ENV" in rows[0]
        assert "=== LLM TEST" in output
        _mock(probes.prompt_llm).assert_called_once()
        assert code == 1

    def test_langchain_ignores_settings_file(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        settings = _write_env(tmp_path / _SETTINGS_NAME, {"VIRTUAL_ENV": "x"})
        probes = self._langchain(
            resolve_claude_settings_path=MagicMock(return_value=str(settings))
        )
        code, output = self._run(probes, tmp_path, capsys)

        assert _claude_settings_rows(output) == []
        assert "=== LLM TEST" in output
        _mock(probes.prompt_llm).assert_called_once()
        assert code == 0
