"""Tests for the effective-value helpers and registry in config_readable."""

import pytest

from mcp_coder.utils.config_readable import (
    DEFAULT_CACHE_REFRESH_MINUTES,
    DEFAULT_DISPATCH_DELAY_SECONDS,
    DEFAULT_EPIC_RUN_LANES,
    DEFAULT_EPIC_RUN_MERGE,
    EPIC_RUN_MERGE_MODES,
    READABLE,
    _epic_run_merge,
    _executor_capacity,
    _positive_int,
)
from mcp_coder.utils.user_config_schema import _CONFIG_SCHEMA


class TestDefaults:
    """Default values the getters and `config get` fall back to."""

    def test_default_values(self) -> None:
        assert DEFAULT_CACHE_REFRESH_MINUTES == 1440
        assert DEFAULT_DISPATCH_DELAY_SECONDS == 15
        assert DEFAULT_EPIC_RUN_LANES == 2
        assert DEFAULT_EPIC_RUN_MERGE == "ask"

    def test_merge_modes(self) -> None:
        assert EPIC_RUN_MERGE_MODES == ("ask", "on", "off")


class TestPositiveInt:
    """_positive_int returns the value or the default with a warning."""

    def test_none_returns_default_without_warning(self) -> None:
        assert _positive_int("sec.key", None, 7) == (7, None)

    def test_positive_value_returned(self) -> None:
        assert _positive_int("sec.key", 5, 7) == (5, None)

    @pytest.mark.parametrize("raw", [0, -3, "x", True])
    def test_invalid_returns_default_with_warning(self, raw: object) -> None:
        value, warning = _positive_int("sec.key", raw, 7)

        assert value == 7
        assert warning is not None
        assert "sec.key" in warning
        assert "7" in warning


class TestExecutorCapacity:
    """_executor_capacity has no default: unset and invalid give None."""

    def test_none_returns_none(self) -> None:
        assert _executor_capacity(None) == (None, None)

    def test_positive_value_returned(self) -> None:
        assert _executor_capacity(4) == (4, None)

    @pytest.mark.parametrize("raw", [0, -1])
    def test_invalid_returns_none_with_warning(self, raw: int) -> None:
        value, warning = _executor_capacity(raw)

        assert value is None
        assert warning is not None
        assert "executor_capacity" in warning


class TestEpicRunMerge:
    """_epic_run_merge accepts exactly ask, on and off."""

    def test_none_returns_default(self) -> None:
        assert _epic_run_merge(None) == ("ask", None)

    @pytest.mark.parametrize("raw", ["ask", "on", "off"])
    def test_valid_modes_pass(self, raw: str) -> None:
        assert _epic_run_merge(raw) == (raw, None)

    @pytest.mark.parametrize("raw", ["yes", "ON"])
    def test_invalid_returns_default_with_warning(self, raw: str) -> None:
        value, warning = _epic_run_merge(raw)

        assert value == "ask"
        assert warning is not None
        assert "epic_run.merge" in warning
        assert raw in warning


class TestRegistry:
    """READABLE lists exactly the schema fields marked readable."""

    def test_registry_matches_schema(self) -> None:
        readable_in_schema = {
            f"{section}.{key}"
            for section, fields in _CONFIG_SCHEMA.items()
            for key, field_def in fields.items()
            if field_def.readable
        }

        assert set(READABLE) == readable_in_schema
