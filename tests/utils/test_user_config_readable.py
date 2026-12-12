"""Tests for get_executor_capacity, get_epic_run_lanes and get_epic_run_merge.

load_config is patched so the real get_config_values and its schema type
check run, without reading the user's config file.
"""

import logging
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.utils.user_config import (
    get_epic_run_lanes,
    get_epic_run_merge,
    get_executor_capacity,
)

_LOAD_CONFIG = "mcp_coder.utils.user_config.load_config"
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
