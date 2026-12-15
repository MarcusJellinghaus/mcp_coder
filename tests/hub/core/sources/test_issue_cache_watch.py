"""Tests for hub.core.sources.issue_cache: the ``keys`` and ``launch_preview`` switches."""

from __future__ import annotations

from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.sources.issue_cache import (
    LAUNCH_PREVIEW,
    ME,
    IssueCacheSource,
)
from tests.hub.builders import make_issue, make_registry
from tests.hub.core.sources.test_issue_cache import (
    G2,
    SESSION,
    _ctx,
    _issues,
    _scope_snapshot,
)
from tests.hub.core.sources.test_issue_cache import fixture_g2 as fixture_g2


def _keys(*keys: IssueKey) -> frozenset[IssueKey]:
    return frozenset(keys)


def test_watched_key_is_an_extra_issue_on_first_poll(g2: G2) -> None:
    watched = _keys(("owner/a", 5), ("owner/a", 3))
    IssueCacheSource(keys=lambda: watched).poll(_ctx())
    assert g2.cache_calls == [
        (["a"], [SESSION], False, {"owner/a": [3, 5]}),
        (["b"], [SESSION], False, None),
    ]


def test_watched_key_matches_repo_casefolded(g2: G2) -> None:
    watched = _keys(("OWNER/A", 4))
    IssueCacheSource(keys=lambda: watched).poll(_ctx(make_registry("a")))
    assert g2.cache_calls == [(["a"], [SESSION], False, {"owner/a": [4]})]


def test_watched_keys_merge_with_scope_rows_without_duplicates(g2: G2) -> None:
    snapshot = _scope_snapshot((7, "closed", ("kept_merged",)))
    watched = _keys(("owner/a", 7), ("owner/a", 2))
    IssueCacheSource(keys=lambda: watched).poll(
        _ctx(make_registry("a", "b"), snapshot=snapshot)
    )
    assert g2.cache_calls == [
        (["a"], [SESSION], False, {"owner/a": [7, 2]}),
        (["b"], [SESSION], False, None),
    ]


def test_closed_watched_issue_stays_after_full_refresh(g2: G2) -> None:
    closed = make_issue(8, repo="owner/a", state="closed")
    g2.cached = {"a": {"owner/a": {**_issues("owner/a", 1), 8: closed}}}
    watched = _keys(("owner/a", 8))
    result = IssueCacheSource(keys=lambda: watched).poll(
        _ctx(make_registry("a"), full=True)
    )
    assert g2.cache_calls == [(["a"], [SESSION], True, {"owner/a": [8]})]
    assert result.issues[("owner/a", 8)].value == closed


def test_keys_are_read_on_every_poll(g2: G2) -> None:
    current: list[frozenset[IssueKey]] = [_keys(("owner/a", 1))]
    source = IssueCacheSource(keys=lambda: current[0])
    source.poll(_ctx(make_registry("a")))
    current[0] = _keys(("owner/a", 2))
    source.poll(_ctx(make_registry("a")))
    assert [call[3] for call in g2.cache_calls] == [{"owner/a": [1]}, {"owner/a": [2]}]


def test_launch_preview_off_skips_preview(g2: G2) -> None:
    g2.cached = {"a": {"owner/a": _issues("owner/a", 1)}}
    result = IssueCacheSource(launch_preview=False).poll(_ctx(make_registry("a")))
    assert LAUNCH_PREVIEW not in result.global_facts
    assert result.global_facts[ME].value == "me"
    assert not g2.eligible_calls
    assert not g2.untrusted_calls
