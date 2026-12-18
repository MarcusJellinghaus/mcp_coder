"""Tests for hub.core.sources.open_prs: the ``prs.comments_handled`` helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from mcp_coder.hub.core.settings import DEFAULTS, Settings
from mcp_coder.hub.core.sources.open_prs import (
    COMMENTS_HANDLED_KEY,
    clean_comments_handled,
    comments_handled_at,
    mark_comments_handled,
    prune_comments_handled,
)

T1 = "2026-12-18T10:00:00+00:00"
T2 = "2026-12-18T11:00:00+00:00"


def test_key_and_default() -> None:
    assert COMMENTS_HANDLED_KEY == "prs.comments_handled"
    assert DEFAULTS["prs"]["comments_handled"] == {}
    assert Settings({}).get(COMMENTS_HANDLED_KEY) == {}


@pytest.mark.parametrize("raw", [None, [], "owner/a#1", 3, ("owner/a#1", T1)])
def test_clean_non_dict_is_empty(raw: object) -> None:
    assert not clean_comments_handled(raw)


def test_clean_drops_non_str_values_and_malformed_keys() -> None:
    raw = {
        "owner/a#1": T1,
        "owner/a#2": 5,
        "owner/a#3": None,
        "owner/a": T1,
        "a#1": T1,
        "owner/a#0": T1,
        "owner/a#x": T1,
        7: T1,
        "Owner/B#4": T2,
    }
    assert clean_comments_handled(raw) == {"owner/a#1": T1, "Owner/B#4": T2}


def test_lookup_is_case_insensitive() -> None:
    settings = Settings({"prs": {"comments_handled": {"Owner/A#7": T1}}})
    assert comments_handled_at(settings, ("owner/a", 7)) == T1
    assert comments_handled_at(settings, ("OWNER/a", 7)) == T1
    assert comments_handled_at(settings, ("owner/a", 8)) is None


def test_lookup_without_stored_map_is_none() -> None:
    assert comments_handled_at(Settings({}), ("owner/a", 7)) is None
    bad = Settings({"prs": {"comments_handled": ["owner/a#7"]}})
    assert comments_handled_at(bad, ("owner/a", 7)) is None


def test_mark_stores_seconds_precision_utc() -> None:
    now = datetime(2026, 12, 18, 12, 0, 5, 987654, tzinfo=timezone(timedelta(hours=2)))
    marked = mark_comments_handled(None, ("Owner/A", 7), now)
    assert marked == {"owner/a#7": "2026-12-18T10:00:05+00:00"}


def test_mark_replaces_other_spelling_and_keeps_others() -> None:
    old = {"OWNER/a#7": T1, "owner/a#8": T1, "bad": T1}
    now = datetime(2026, 12, 18, 11, 0, tzinfo=UTC)
    marked = mark_comments_handled(old, ("owner/a", 7), now)
    assert marked == {"owner/a#8": T1, "owner/a#7": T2}


def test_prune_keeps_unlisted_repos_and_open_prs_drops_missing() -> None:
    stored = {"owner/a#7": T1, "owner/a#8": T1, "Owner/B#3": T2, "x/y#1": T1}
    open_prs = {"owner/a": frozenset({7}), "owner/b": frozenset({3})}
    assert prune_comments_handled(stored, open_prs) == {
        "owner/a#7": T1,
        "Owner/B#3": T2,
        "x/y#1": T1,
    }


def test_prune_without_lists_keeps_everything() -> None:
    stored = {"owner/a#7": T1}
    assert prune_comments_handled(stored, {}) == stored
