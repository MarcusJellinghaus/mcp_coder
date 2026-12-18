"""Tests for hub.core.sources.pr_health: the fields of open-PR rows (``OPEN_PRS``)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_coder.hub.core.sources.pr_health import PrHealthSource
from tests.hub.core.sources.test_pr_health_open_prs import (
    FINAL,
    REPO_URL,
    Env,
    _ctx,
    _open_prs,
    _pr,
)
from tests.hub.core.sources.test_pr_health_open_prs import fixture_env as fixture_env
from tests.hub.fakes import FakeClock


@pytest.mark.parametrize(
    ("label", "expected"),
    [("owner:topic-8", True), ("OWNER:topic-8", True), ("fork:topic-8", False)],
)
def test_row_same_repo_from_head_label(env: Env, label: str, expected: bool) -> None:
    pr = _pr(8)
    pr["head_label"] = label
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.same_repo is expected


def test_row_without_head_label_is_a_fork(env: Env) -> None:
    pr = _pr(8)
    del pr["head_label"]  # type: ignore[misc]
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.same_repo is False


def test_old_shaped_pr_gets_defaults(env: Env) -> None:
    pr = _pr(8)
    for name in ("title", "html_url", "assignees", "requested_reviewers"):
        del pr[name]  # type: ignore[misc]
    env.prs[REPO_URL] = [pr]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert row.title == ""
    assert row.url == "https://github.com/owner/repo/pull/8"
    assert row.assignees == ()
    assert row.requested_reviewers == ()


def test_row_carries_the_pr_fields(env: Env) -> None:
    env.prs[REPO_URL] = [
        _pr(8, user="dev", branch="b", assignees=("a",), reviewers=("r",))
    ]

    row = _open_prs(PrHealthSource(clock=FakeClock()), _ctx()).rows[0]

    assert (row.title, row.url, row.author) == ("PR 8", f"{REPO_URL}/pull/8", "dev")
    assert (row.assignees, row.draft, row.head_branch) == (("a",), False, "b")
    assert row.requested_reviewers == ("r",)
    assert row.health == replace(FINAL, pr_number=8)
    assert row.error is None
