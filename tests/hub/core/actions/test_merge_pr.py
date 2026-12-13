"""Tests for hub.core.actions.merge: the ``merge_pr`` action of PR rows."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions import merge as merge_action
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.merge import MERGE, MERGE_PR
from mcp_coder.hub.core.assess.pr_cell import (
    PR_CELL,
    PR_NO_LAUNCH,
    PR_SAME_REPO,
    PrCell,
)
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.workflow_steps.merge import MergeOutcome
from tests.hub.builders import DEFAULT_REPO, make_registry, make_row, make_snapshot

SHA = "0123456789abcdef0123456789abcdef01234567"
KEY = (DEFAULT_REPO, 7)
REPO_URL = "https://github.com/owner/repo"

_ABSENT: Any = object()


def _pr(**overrides: Any) -> PrCell:
    values: dict[str, Any] = {
        "number": 7,
        "url": f"{REPO_URL}/pull/7",
        "branch": "fix-x",
        "head_sha": SHA,
        "base_branch": "main",
        "draft": False,
        "merge_ready": True,
        "mergeable_state": "clean",
    }
    values.update(overrides)
    return PrCell(**values)


def _row(
    *,
    pr: PrCell | None = _ABSENT,
    same_repo: bool | None = True,
    no_launch: bool | None = False,
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {}
    pr_value = _pr() if pr is _ABSENT else pr
    if pr_value is not None:
        cells[PR_CELL.name] = pr_value
    if same_repo is not None:
        cells[PR_SAME_REPO.name] = same_repo
    if no_launch is not None:
        cells[PR_NO_LAUNCH.name] = no_launch
    values: dict[str, Any] = {
        "key": KEY,
        "title": "PR 7",
        "url": f"{REPO_URL}/pull/7",
        "selected_by": ("unlinked_prs",),
        "kind": "pr",
        "cells": CellMap(cells),
    }
    values.update(overrides)
    return make_row(**values)


def _ctx(row: RowView, *, options: HubOptions | None = None) -> ActionContext:
    return ActionContext(
        options=options or HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(rows=[row], issues={}),
        repo=None,
    )


class _FakeMerge:
    """Scripted ``run_auto_merge`` patched into the action module."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.outcome: MergeOutcome | Exception = MergeOutcome("merged")
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.finish_calls: list[Any] = []
        self.cache_calls: list[Any] = []
        monkeypatch.setattr(merge_action, "run_auto_merge", self.run_auto_merge)
        monkeypatch.setattr(
            merge_action, "finish_merge_outcome", self.finish_calls.append
        )
        monkeypatch.setattr(
            merge_action,
            "update_issue_labels_in_cache",
            lambda *a: self.cache_calls.append(a),
        )

    def run_auto_merge(self, *args: Any, **kwargs: Any) -> MergeOutcome:
        """Record the call; return or raise the scripted outcome."""
        self.calls.append((args, kwargs))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch: pytest.MonkeyPatch) -> _FakeMerge:
    """The scripted merge chain."""
    return _FakeMerge(monkeypatch)


# ------------------------------------------------------------------ applies


def test_applies_for_merge_ready_same_repo_pr_row() -> None:
    assert MERGE_PR.applies(_row(), None, make_snapshot()) is True


@pytest.mark.parametrize(
    "row",
    [
        pytest.param(make_row(cells=CellMap({PR_CELL.name: _pr()})), id="issue-row"),
        pytest.param(_row(pr=_pr(merge_ready=False)), id="not-merge-ready"),
        pytest.param(_row(pr=_pr(draft=True)), id="draft"),
        pytest.param(_row(pr=None), id="no-pr-cell"),
        pytest.param(_row(pr=_pr(branch=None)), id="no-branch"),
        pytest.param(_row(pr=_pr(head_sha=None)), id="no-head-sha"),
        pytest.param(_row(pr=_pr(number=None)), id="no-number"),
        pytest.param(_row(stale=frozenset({"pr_health"})), id="pr-health-stale"),
        pytest.param(_row(same_repo=False), id="fork"),
        pytest.param(_row(same_repo=None), id="same-repo-unknown"),
        pytest.param(_row(no_launch=True), id="no-launch"),
        pytest.param(_row(no_launch=None), id="no-launch-unknown"),
    ],
)
def test_applies_false(row: RowView) -> None:
    assert MERGE_PR.applies(row, None, make_snapshot()) is False


def test_applies_false_without_row() -> None:
    assert MERGE_PR.applies(None, None, make_snapshot()) is False


def test_issue_merge_does_not_apply_to_pr_rows() -> None:
    assert MERGE.applies(_row(), None, make_snapshot()) is False


def test_action_flags_and_registration() -> None:
    assert MERGE_PR.inline is False
    assert MERGE_PR.long_running is True
    assert MERGE_PR.busy_label == "merging…"
    assert MERGE_PR.scope == "row"
    assert MERGE_PR.label == "Merge"
    assert MERGE_PR in ACTIONS
    assert MERGE_PR.order == 71
    assert MERGE_PR.order != MERGE.order
    orders = [action.order for action in ACTIONS]
    assert orders.count(MERGE_PR.order) == 1


def test_confirm_names_pr_and_base() -> None:
    assert MERGE_PR.confirm is not None
    assert MERGE_PR.confirm(_row()) == "Squash-merge PR #7 into main?"


# ---------------------------------------------------------------------- run


def test_run_merged(fake: _FakeMerge) -> None:
    row = _row()
    result = MERGE_PR.run(_ctx(row), row)
    assert result.ok is True
    assert result.message == "merged PR #7"
    assert result.refresh == {"pr_health": False}
    assert result.force == {"pr_health": frozenset({KEY})}
    assert not result.issues
    assert not result.memory
    assert fake.calls == [((REPO_URL, "fix-x"), {"verified_sha": SHA})]
    assert not fake.finish_calls
    assert not fake.cache_calls


@pytest.mark.parametrize(
    ("outcome", "message"),
    [
        (MergeOutcome("pr_created", reason="pr_changed"), "PR changed — not merged"),
        (
            MergeOutcome("pr_created", reason="dirty"),
            "PR has merge conflicts — not merged",
        ),
        (MergeOutcome("merge_failed", reason="merge_failed"), "merge failed: see log"),
    ],
)
def test_run_not_merged(fake: _FakeMerge, outcome: MergeOutcome, message: str) -> None:
    fake.outcome = outcome
    row = _row()
    result = MERGE_PR.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == message
    assert result.refresh == {"pr_health": False}
    assert result.force == {"pr_health": frozenset({KEY})}
    assert not result.issues
    assert not fake.finish_calls
    assert not fake.cache_calls


def test_run_error_is_not_ok(fake: _FakeMerge) -> None:
    fake.outcome = RuntimeError("boom")
    row = _row()
    result = MERGE_PR.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "merge error: boom"
    assert result.refresh == {"pr_health": False}
    assert result.force == {"pr_health": frozenset({KEY})}


def test_run_refused_under_no_launch(fake: _FakeMerge) -> None:
    row = _row()
    result = MERGE_PR.run(_ctx(row, options=HubOptions(no_launch=True)), row)
    assert result.ok is False
    assert "--no-launch" in result.message
    assert not fake.calls


def test_run_without_row_or_applicable_cell_merges_nothing(fake: _FakeMerge) -> None:
    row = _row()
    assert MERGE_PR.run(_ctx(row), None).message == "nothing to merge"
    fork = _row(same_repo=False)
    result = MERGE_PR.run(_ctx(fork), fork)
    assert result.ok is False
    assert result.message == "nothing to merge"
    assert not result.force
    assert not fake.calls
