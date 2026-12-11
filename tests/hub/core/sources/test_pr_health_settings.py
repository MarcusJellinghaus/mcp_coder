"""Tests for hub.core.sources.pr_health: the ``prs.unlinked`` setting helper."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import (
    UNLINKED_KEY,
    UNLINKED_MODES,
    unlinked_mode,
)


def _settings(value: Any) -> Settings:
    return Settings({"prs": {"unlinked": value}})


def test_default_is_mine() -> None:
    assert unlinked_mode(Settings({})) == "mine"


def test_key_and_modes() -> None:
    assert UNLINKED_KEY == "prs.unlinked"
    assert UNLINKED_MODES == ("mine", "all", "none")


@pytest.mark.parametrize("mode", ["mine", "all", "none"])
def test_valid_modes_round_trip(mode: str) -> None:
    assert unlinked_mode(_settings(mode)) == mode


@pytest.mark.parametrize("value", ["ALL", 3, None, []])
def test_invalid_value_reads_as_mine(value: Any) -> None:
    assert unlinked_mode(_settings(value)) == "mine"
