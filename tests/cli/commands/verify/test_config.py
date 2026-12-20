"""Tests for the warning rows rendered in the CONFIG section."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.config import (
    _print_analyse_action_warning,
    _print_retired_env_var_warning,
)
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder

from .conftest import (
    _assert_value_at_column,
    _expected_value_column,
    err_sections,
    fake_probes,
    run_verify,
)


class TestRetiredEnvVarWarning:
    """``_print_retired_env_var_warning`` renders through the CONFIG builder."""

    def test_retired_env_var_row_widens_config_section(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        old = "MCP_CODER_LLM_LANGCHAIN_ENDPOINT"
        monkeypatch.setenv(old, "https://relay.example/v1")
        out = SectionBuilder()
        out.open("CONFIG")
        out.add(Row("Config file", "[OK]", "ok"))
        _print_retired_env_var_warning(STATUS_SYMBOLS, out)
        out.close()
        lines = capsys.readouterr().out.splitlines()
        config_line = next(line for line in lines if "Config file" in line)
        retired_line = next(line for line in lines if old in line)
        col = _expected_value_column(label_width=len(old))
        assert col == 42
        for line in (config_line, retired_line):
            _assert_value_at_column(line, col)


def _render_warning(
    project_dir: Path, probe: MagicMock, capsys: pytest.CaptureFixture[str]
) -> str:
    """Run ``_print_analyse_action_warning`` inside a CONFIG section; return output."""
    out = SectionBuilder()
    out.open("CONFIG")
    out.add(Row("Config file", "[OK]", "ok"))
    _print_analyse_action_warning(project_dir, probe, out)
    out.close()
    return capsys.readouterr().out


class TestAnalyseActionWarning:
    """``_print_analyse_action_warning`` flags a half-done ``/analyse`` setup."""

    def test_flag_on_file_missing_warns(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        output = _render_warning(tmp_path, MagicMock(return_value=True), capsys)
        line = next(
            line for line in output.splitlines() if "analyse-command.yml" in line
        )
        assert STATUS_SYMBOLS["warning"] in line
        assert "analyse-command.yml is missing" in output
        assert "define-labels --generate-github-actions" in output

    def test_flag_on_file_present_no_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        action = tmp_path / ".github" / "workflows" / "analyse-command.yml"
        action.parent.mkdir(parents=True)
        action.write_text("name: analyse\n", encoding="utf-8")
        output = _render_warning(tmp_path, MagicMock(return_value=True), capsys)
        assert "analyse-command.yml" not in output

    def test_flag_off_no_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probe = MagicMock(return_value=False)
        output = _render_warning(tmp_path, probe, capsys)
        assert "analyse-command.yml" not in output
        probe.assert_called_once_with(tmp_path)

    @pytest.mark.parametrize("error", [ValueError("bad"), AttributeError("bad")])
    def test_probe_error_no_row(
        self,
        error: Exception,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        output = _render_warning(tmp_path, MagicMock(side_effect=error), capsys)
        assert "analyse-command.yml" not in output

    def test_verify_wires_project_dir_into_config(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probe = MagicMock(return_value=True)
        run_verify(fake_probes(issue_conversation=probe), project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert "CONFIG" not in err_sections(output)
        probe.assert_called_once_with(tmp_path.resolve())
        assert "analyse-command.yml is missing" in output
