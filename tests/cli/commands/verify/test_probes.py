"""Tests for VerifyProbes: the real probes and the fake_probes test defaults."""

import dataclasses
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes, real_probes
from mcp_coder.utils.verify_render import STATUS_SYMBOLS

from .conftest import fake_probes, run_verify


def test_fake_probes_default_run_exits_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every default probe is OK: no [ERR] row, only the fake LLM is called."""
    probes = fake_probes()

    assert run_verify(probes, project_dir=str(tmp_path)) == 0

    assert STATUS_SYMBOLS["failure"] not in capsys.readouterr().out
    assert isinstance(probes.prompt_llm, MagicMock)
    probes.prompt_llm.assert_called_once()


def test_fake_probes_override_failing_git_exits_1(tmp_path: Path) -> None:
    """An override replaces one default probe."""
    probes = fake_probes(
        verify_git=MagicMock(
            return_value={"branch": {"ok": False, "value": "x"}, "overall_ok": False}
        )
    )

    assert run_verify(probes, project_dir=str(tmp_path)) == 1


def test_real_probes_fields_are_callables() -> None:
    """The real probes are built without calling any of them."""
    probes = real_probes()

    assert isinstance(probes, VerifyProbes)
    for field in dataclasses.fields(probes):
        assert callable(getattr(probes, field.name)), field.name
