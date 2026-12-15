"""Tests for CONFIG section integration in the verify script."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes

from .conftest import _mlflow_not_installed, fake_probes, run_verify


def _probes(config_result: dict[str, Any]) -> VerifyProbes:
    """Fake probes with Claude active and ``verify_config`` returning *config_result*."""
    return fake_probes(
        verify_config=MagicMock(return_value=config_result),
        verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
    )


def _config_ok() -> dict[str, Any]:
    """Return a verify_config result with no errors."""
    return {
        "entries": [
            {"label": "Config file", "status": "ok", "value": "/fake/config.toml"},
        ],
        "has_error": False,
    }


def _config_error() -> dict[str, Any]:
    """Return a verify_config result with invalid TOML error."""
    return {
        "entries": [
            {"label": "Config file", "status": "error", "value": "invalid TOML"},
            {"label": "Parse error", "status": "error", "value": "TOML parse error"},
        ],
        "has_error": True,
    }


def _config_warning() -> dict[str, Any]:
    """Return a verify_config result with missing file warning."""
    return {
        "entries": [
            {"label": "Config file", "status": "warning", "value": "not found"},
            {
                "label": "Expected path",
                "status": "info",
                "value": str(Path.home() / ".mcp_coder" / "config.toml"),
            },
            {
                "label": "Hint",
                "status": "info",
                "value": "Run 'mcp-coder init' to create a default config",
            },
        ],
        "has_error": False,
    }


class TestConfigSectionInVerify:
    """Tests for CONFIG section integration in the verify script."""

    def test_config_section_displayed_first(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """CONFIG section appears in output before BASIC VERIFICATION."""
        run_verify(_probes(_config_ok()), project_dir=str(tmp_path))
        output = capsys.readouterr().out

        config_pos = output.index("CONFIG")
        basic_pos = output.index("BASIC VERIFICATION")
        assert config_pos < basic_pos

    def test_config_invalid_toml_causes_exit_1(self, tmp_path: Path) -> None:
        """verify_config returning has_error=True causes exit code 1."""
        exit_code = run_verify(_probes(_config_error()), project_dir=str(tmp_path))

        assert exit_code == 1

    def test_config_missing_shows_warning(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Missing config shows warning symbol and 'not found' in output."""
        run_verify(_probes(_config_warning()), project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "CONFIG" in output
        assert "not found" in output
