"""Tests for the JENKINS section function."""

from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.jenkins import print_jenkins_sections
from mcp_coder.utils.verify_render import SectionBuilder

from .conftest import fake_probes


def test_no_jenkins_config_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    """Both results empty (``[jenkins]`` unset): no section at all."""
    probes = fake_probes(verify_jenkins=MagicMock(return_value=({}, {})))
    with SectionBuilder() as out:
        print_jenkins_sections(probes, out)
    assert capsys.readouterr().out == ""


def test_server_only_prints_jenkins_section(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A server result without a jobs result prints JENKINS only."""
    server = {"server": {"ok": True, "value": "reachable"}, "overall_ok": True}
    probes = fake_probes(verify_jenkins=MagicMock(return_value=(server, {})))
    with SectionBuilder() as out:
        print_jenkins_sections(probes, out)
    output = capsys.readouterr().out
    assert "=== JENKINS " in output
    assert "JENKINS JOBS" not in output
