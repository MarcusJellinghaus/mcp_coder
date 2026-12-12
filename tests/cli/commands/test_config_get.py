"""Tests for the `mcp-coder config get` command.

load_config is patched so the real get_readable_values, get_config_values and
schema type check run, without reading the user's config file.
"""

import json
import logging
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.cli.main import main

_LOAD_CONFIG = "mcp_coder.utils.user_config.load_config"


def _run(argv: list[str], config: dict[str, Any]) -> int:
    with (
        patch("sys.argv", ["mcp-coder", "config", *argv]),
        patch(_LOAD_CONFIG, return_value=config),
    ):
        return main()


class TestConfigGetSingleKey:
    """One registry key prints the bare value."""

    def test_default_value(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert _run(["get", "epic_run.lanes"], {}) == 0
        assert capsys.readouterr().out == "2\n"

    def test_unset_value_prints_empty_line(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get", "coordinator.executor_capacity"], {}) == 0
        assert capsys.readouterr().out == "\n"

    def test_out_of_range_falls_back_with_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get", "epic_run.lanes"], {"epic_run": {"lanes": 0}}) == 0
        captured = capsys.readouterr()
        assert captured.out == "2\n"
        assert "Warning:" in captured.err
        assert "lanes" in captured.err

    def test_out_of_range_json_has_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert (
            _run(["get", "epic_run.lanes", "--json"], {"epic_run": {"lanes": 0}}) == 0
        )
        entry = json.loads(capsys.readouterr().out)["epic_run.lanes"]
        assert entry["value"] == 2
        assert entry["source"] == "default"
        assert "warning" in entry

    @pytest.mark.parametrize("extra", [[], ["--json"]])
    def test_wrong_type_exits_1(
        self, extra: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _run(["get", "epic_run.lanes", *extra], {"epic_run": {"lanes": "3"}})
        captured = capsys.readouterr()
        assert result == 1
        assert captured.out == ""
        assert "lanes" in captured.err


class TestConfigGetSection:
    """A section or no argument prints `key = value` lines."""

    def test_section_lines(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert _run(["get", "epic_run"], {"epic_run": {"merge": "on"}}) == 0
        assert capsys.readouterr().out.splitlines() == [
            "epic_run.lanes = 2",
            "epic_run.merge = on",
        ]

    def test_all_keys_in_registry_order(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get"], {}) == 0
        lines = capsys.readouterr().out.splitlines()
        assert [line.split(" = ")[0] for line in lines] == [
            "coordinator.executor_capacity",
            "coordinator.cache_refresh_minutes",
            "coordinator.dispatch_delay_seconds",
            "epic_run.lanes",
            "epic_run.merge",
        ]
        assert "coordinator.executor_capacity = " in lines

    def test_section_json(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert _run(["get", "epic_run", "--json"], {"epic_run": {"merge": "on"}}) == 0
        assert json.loads(capsys.readouterr().out) == {
            "epic_run.lanes": {"value": 2, "source": "default"},
            "epic_run.merge": {"value": "on", "source": "config"},
        }

    def test_wrong_type_falls_back_with_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get", "epic_run"], {"epic_run": {"lanes": "3"}}) == 0
        captured = capsys.readouterr()
        assert "epic_run.lanes = 2" in captured.out.splitlines()
        assert "Warning:" in captured.err
        assert "lanes" in captured.err

    def test_wrong_type_json_falls_back_with_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get", "epic_run", "--json"], {"epic_run": {"lanes": "3"}}) == 0
        captured = capsys.readouterr()
        entry = json.loads(captured.out)["epic_run.lanes"]
        assert entry["value"] == 2
        assert entry["source"] == "default"
        assert "warning" in entry
        assert "lanes" in captured.err


class TestConfigGetErrors:
    """Unparseable config, non-readable keys and a missing subcommand."""

    def test_unparseable_config_exits_1(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with (
            patch("sys.argv", ["mcp-coder", "config", "get"]),
            patch(_LOAD_CONFIG, side_effect=ValueError("bad TOML")),
        ):
            result = main()
        captured = capsys.readouterr()
        assert result == 1
        assert captured.out == ""
        assert "bad TOML" in captured.err

    @pytest.mark.parametrize(
        "key",
        [
            "github.token",
            "llm.langchain.api_key",
            "jenkins.api_token",
            "epic",
            "nosuch.key",
        ],
    )
    def test_not_readable_exits_2(
        self, key: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["get", key], {}) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{key}: not readable via config get" in captured.err

    def test_no_subcommand_shows_help_hint(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", ["mcp-coder", "config"]):
                result = main()

        assert result == 1
        assert "Please specify a config subcommand" in caplog.text
        assert "Try 'mcp-coder config --help' for more information." in caplog.text
