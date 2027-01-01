"""Tests for get_executor_capacity, get_epic_run_lanes and get_epic_run_merge.

load_config is patched so the real get_config_values and its schema type
check run, without reading the user's config file.
"""

import logging
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.utils.config_readable import READABLE
from mcp_coder.utils.user_config import (
    get_epic_run_lanes,
    get_epic_run_merge,
    get_executor_capacity,
    get_readable_values,
)
from mcp_coder.utils.user_config_schema import FieldDef

_LOAD_CONFIG = "mcp_coder.utils.user_config.load_config"
_GET_FIELD_DEF = "mcp_coder.utils.user_config._get_field_def"
_LOGGER = "mcp_coder.utils.user_config"


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


class TestGetExecutorCapacity:
    """get_executor_capacity returns None when unset or invalid."""

    @pytest.mark.parametrize("config", [{}, {"coordinator": {}}])
    def test_absent_returns_none(self, config: dict[str, Any]) -> None:
        with patch(_LOAD_CONFIG, return_value=config):
            assert get_executor_capacity() is None

    def test_configured_value_returned(self) -> None:
        with patch(
            _LOAD_CONFIG, return_value={"coordinator": {"executor_capacity": 4}}
        ):
            assert get_executor_capacity() == 4

    def test_zero_returns_none_with_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            caplog.at_level(logging.WARNING, logger=_LOGGER),
            patch(_LOAD_CONFIG, return_value={"coordinator": {"executor_capacity": 0}}),
        ):
            result = get_executor_capacity()

        assert result is None
        assert any("executor_capacity" in m for m in _warnings(caplog))

    @pytest.mark.parametrize("value", ["4", True])
    def test_wrong_type_raises_value_error(self, value: object) -> None:
        with (
            patch(
                _LOAD_CONFIG, return_value={"coordinator": {"executor_capacity": value}}
            ),
            pytest.raises(ValueError, match="executor_capacity"),
        ):
            get_executor_capacity()


class TestGetEpicRunLanes:
    """get_epic_run_lanes defaults to 2."""

    @pytest.mark.parametrize("config", [{}, {"epic_run": {}}])
    def test_absent_returns_default(self, config: dict[str, Any]) -> None:
        with patch(_LOAD_CONFIG, return_value=config):
            assert get_epic_run_lanes() == 2

    def test_configured_value_returned(self) -> None:
        with patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": 3}}):
            assert get_epic_run_lanes() == 3

    def test_zero_returns_default_with_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            caplog.at_level(logging.WARNING, logger=_LOGGER),
            patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": 0}}),
        ):
            result = get_epic_run_lanes()

        assert result == 2
        assert any("epic_run.lanes" in m for m in _warnings(caplog))

    def test_string_raises_value_error(self) -> None:
        with (
            patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": "3"}}),
            pytest.raises(ValueError, match="lanes"),
        ):
            get_epic_run_lanes()


class TestGetEpicRunMerge:
    """get_epic_run_merge defaults to 'ask'."""

    @pytest.mark.parametrize("config", [{}, {"epic_run": {}}])
    def test_absent_returns_default(self, config: dict[str, Any]) -> None:
        with patch(_LOAD_CONFIG, return_value=config):
            assert get_epic_run_merge() == "ask"

    def test_configured_value_returned(self) -> None:
        with patch(_LOAD_CONFIG, return_value={"epic_run": {"merge": "on"}}):
            assert get_epic_run_merge() == "on"

    def test_unknown_mode_returns_default_with_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            caplog.at_level(logging.WARNING, logger=_LOGGER),
            patch(_LOAD_CONFIG, return_value={"epic_run": {"merge": "yes"}}),
        ):
            result = get_epic_run_merge()

        assert result == "ask"
        assert any("epic_run.merge" in m for m in _warnings(caplog))

    def test_bool_raises_value_error(self) -> None:
        with (
            patch(_LOAD_CONFIG, return_value={"epic_run": {"merge": True}}),
            pytest.raises(ValueError, match="merge"),
        ):
            get_epic_run_merge()


class TestGetReadableValues:
    """get_readable_values selects readable keys and reports value and source."""

    def test_none_selector_returns_all_defaults_in_registry_order(self) -> None:
        with patch(_LOAD_CONFIG, return_value={}):
            result = get_readable_values(None)

        assert list(result) == list(READABLE)
        assert all(entry["source"] == "default" for entry in result.values())
        assert all("warning" not in entry for entry in result.values())
        assert result["coordinator.executor_capacity"]["value"] is None

    def test_section_selector_returns_section_keys(self) -> None:
        with patch(_LOAD_CONFIG, return_value={"epic_run": {"merge": "on"}}):
            result = get_readable_values("epic_run")

        assert result == {
            "epic_run.lanes": {"value": 2, "source": "default"},
            "epic_run.merge": {"value": "on", "source": "config"},
        }

    def test_single_key_selector_returns_one_key(self) -> None:
        with patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": 3}}):
            result = get_readable_values("epic_run.lanes")

        assert result == {"epic_run.lanes": {"value": 3, "source": "config"}}

    @pytest.mark.parametrize(
        "selector",
        [
            "epic",
            "github",
            "github.token",
            "llm.langchain.api_key",
            "epic_run.lanes.x",
        ],
    )
    def test_non_matching_selector_returns_empty(self, selector: str) -> None:
        with patch(_LOAD_CONFIG, return_value={}):
            assert get_readable_values(selector) == {}

    def test_out_of_range_falls_back_to_default_with_warning(self) -> None:
        with patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": 0}}):
            result = get_readable_values("epic_run.lanes")

        entry = result["epic_run.lanes"]
        assert entry["value"] == 2
        assert entry["source"] == "default"
        assert "'0'" in entry["warning"]

    def test_wrong_type_single_key_raises(self) -> None:
        with (
            patch(_LOAD_CONFIG, return_value={"epic_run": {"lanes": "3"}}),
            pytest.raises(ValueError, match="lanes"),
        ):
            get_readable_values("epic_run.lanes")

    @pytest.mark.parametrize("selector", ["epic_run", None])
    def test_wrong_type_multi_key_falls_back_with_warning(
        self, selector: str | None
    ) -> None:
        config = {"epic_run": {"lanes": "3", "merge": "off"}}
        with patch(_LOAD_CONFIG, return_value=config):
            result = get_readable_values(selector)

        lanes = result["epic_run.lanes"]
        assert lanes["value"] == 2
        assert lanes["source"] == "default"
        assert "lanes" in lanes["warning"]
        assert "expected int, got str" in lanes["warning"]
        assert result["epic_run.merge"] == {"value": "off", "source": "config"}

    @pytest.mark.parametrize("selector", ["epic_run.lanes", "epic_run", None])
    def test_unparseable_config_raises(self, selector: str | None) -> None:
        with (
            patch(_LOAD_CONFIG, side_effect=ValueError("invalid TOML")),
            pytest.raises(ValueError, match="invalid TOML"),
        ):
            get_readable_values(selector)

    def test_env_var_reports_env_source(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("X_MERGE", "on")
        field = FieldDef(str, env_var="X_MERGE", readable=True)
        with (
            patch(_LOAD_CONFIG, return_value={}),
            patch(_GET_FIELD_DEF, return_value=field),
        ):
            result = get_readable_values("epic_run.merge")

        assert result == {"epic_run.merge": {"value": "on", "source": "env"}}
