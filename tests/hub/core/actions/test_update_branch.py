"""Tests for hub.core.actions.update_branch: merge the base into a behind PR."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions import update_branch as update_branch_action
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.update_branch import ERROR_MESSAGE, UPDATE_BRANCH
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.assess.pr_cell import (
    PR_CELL,
    PR_NO_LAUNCH,
    PR_SAME_REPO,
    PrCell,
)
from mcp_coder.hub.core.labels import StatusInfo, catalogue_from_config
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.pr_rows import PR_AUTHOR
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import SOURCE_NAME
from mcp_coder.mcp_workspace_github import UpdateBranchResult
from tests.hub.builders import DEFAULT_REPO, make_registry, make_row, make_snapshot

REAL = catalogue_from_config(load_labels_config(get_labels_config_path()))
SHA = "0123456789abcdef0123456789abcdef01234567"
REPO_URL = "https://github.com/owner/repo"
REFUSED = "Update refused (422): expected head sha didn't match"

_ABSENT: Any = object()


def _status(internal_id: str) -> StatusInfo:
    return next(s for s in REAL.statuses.values() if s.internal_id == internal_id)


def _pr(**overrides: Any) -> PrCell:
    values: dict[str, Any] = {
        "number": 7,
        "head_sha": SHA,
        "base_branch": "main",
        "mergeable_state": "behind",
    }
    values.update(overrides)
    return PrCell(**values)


def _session(no_launch: bool = False) -> SessionCell:
    return SessionCell(
        folder=None,
        git=None,
        active=None,
        to_be_deleted=False,
        session_count=0,
        kind=None,
        no_launch=no_launch,
        capacity=None,
        open_mode=None,
        can_delete=False,
    )


def _issue_row(
    *,
    status_id: str = "pr_created",
    pr: PrCell | None = _ABSENT,
    session: SessionCell | None = _ABSENT,
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {}
    pr_value = _pr() if pr is _ABSENT else pr
    session_value = _session() if session is _ABSENT else session
    if pr_value is not None:
        cells[PR_CELL.name] = pr_value
    if session_value is not None:
        cells[SESSION_CELL.name] = session_value
    return make_row(status=_status(status_id), cells=CellMap(cells), **overrides)


def _pr_row(
    *,
    pr: PrCell | None = _ABSENT,
    same_repo: bool | None = True,
    no_launch: bool | None = False,
    author: str = "alice",
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {PR_AUTHOR.name: author}
    pr_value = _pr() if pr is _ABSENT else pr
    if pr_value is not None:
        cells[PR_CELL.name] = pr_value
    if same_repo is not None:
        cells[PR_SAME_REPO.name] = same_repo
    if no_launch is not None:
        cells[PR_NO_LAUNCH.name] = no_launch
    values: dict[str, Any] = {
        "key": (DEFAULT_REPO, 7),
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
        snapshot=make_snapshot(rows=[row]),
        repo=None,
    )


class _FakeManager:
    """Scripted ``PullRequestManager`` patched into the action module."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.result: UpdateBranchResult = {
            "outcome": "accepted",
            "message": "",
            "status": 202,
        }
        self.urls: list[str] = []
        self.calls: list[tuple[int, str | None]] = []
        monkeypatch.setattr(update_branch_action, "PullRequestManager", self._factory)

    def _factory(self, *, repo_url: str) -> _FakeManager:
        self.urls.append(repo_url)
        return self

    def update_branch(
        self, pr_number: int, expected_head_sha: str | None = None
    ) -> UpdateBranchResult:
        """Record the call; return the scripted result."""
        self.calls.append((pr_number, expected_head_sha))
        return self.result


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch: pytest.MonkeyPatch) -> _FakeManager:
    """The scripted pull request manager."""
    return _FakeManager(monkeypatch)


# ------------------------------------------------------------------ applies


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        pytest.param(_issue_row(), True, id="base"),
        pytest.param(_issue_row(held=True), False, id="held"),
        pytest.param(
            _issue_row(stale=frozenset({SOURCE_NAME})), False, id="stale-pr-health"
        ),
        pytest.param(
            _issue_row(pr=_pr(escalation_target="failing_ci")),
            False,
            id="escalation-target",
        ),
        pytest.param(
            _issue_row(session=_session(no_launch=True)), False, id="no-launch"
        ),
        pytest.param(_issue_row(session=None), False, id="no-session-cell"),
        pytest.param(_issue_row(pr=None), False, id="no-pr-cell"),
        pytest.param(
            _issue_row(pr=_pr(mergeable_state="dirty")), False, id="not-behind"
        ),
        pytest.param(_issue_row(pr=_pr(head_sha=None)), False, id="no-head-sha"),
        pytest.param(_issue_row(status_id="merge_failed"), False, id="not-pr-created"),
    ],
)
def test_applies_on_issue_rows(row: RowView, expected: bool) -> None:
    assert UPDATE_BRANCH.applies(row, None, make_snapshot()) is expected


def test_does_not_apply_without_row() -> None:
    assert UPDATE_BRANCH.applies(None, None, make_snapshot()) is False


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        pytest.param(_pr_row(), True, id="base"),
        pytest.param(_pr_row(same_repo=False), False, id="fork"),
        pytest.param(_pr_row(author="dependabot[bot]"), False, id="dependabot"),
        pytest.param(
            _pr_row(author="Dependabot[Bot]"), False, id="dependabot-mixed-case"
        ),
        pytest.param(_pr_row(no_launch=True), False, id="no-launch"),
        pytest.param(
            _pr_row(stale=frozenset({SOURCE_NAME})), False, id="stale-pr-health"
        ),
        pytest.param(_pr_row(pr=_pr(mergeable_state="clean")), False, id="clean"),
    ],
)
def test_applies_on_pr_rows(row: RowView, expected: bool) -> None:
    assert UPDATE_BRANCH.applies(row, None, make_snapshot()) is expected


# ---------------------------------------------------------------------- run


@pytest.mark.parametrize("make", [_issue_row, _pr_row], ids=["issue", "pr"])
def test_run_sends_pr_number_and_expected_head_sha(
    fake: _FakeManager, make: Any
) -> None:
    row = make()
    UPDATE_BRANCH.run(_ctx(row), row)
    assert fake.urls == [REPO_URL]
    assert fake.calls == [(7, SHA)]


@pytest.mark.parametrize("make", [_issue_row, _pr_row], ids=["issue", "pr"])
@pytest.mark.parametrize(
    ("outcome", "message", "ok", "expected_message", "refreshes"),
    [
        pytest.param(
            "accepted", "", True, "Branch update started for PR #7", True, id="accepted"
        ),
        pytest.param("refused", REFUSED, False, REFUSED, True, id="refused"),
        pytest.param("error", "", False, ERROR_MESSAGE, False, id="error"),
    ],
)
def test_run_outcomes(  # pylint: disable=too-many-arguments
    fake: _FakeManager,
    make: Any,
    outcome: Any,
    message: str,
    ok: bool,
    expected_message: str,
    refreshes: bool,
) -> None:
    fake.result = {"outcome": outcome, "message": message, "status": None}
    row = make()
    result = UPDATE_BRANCH.run(_ctx(row), row)
    assert result.ok is ok
    assert result.message == expected_message
    if refreshes:
        assert result.refresh == {SOURCE_NAME: False}
        assert result.force == {SOURCE_NAME: frozenset({row.key})}
    else:
        assert not result.refresh
        assert not result.force


def test_run_refused_under_no_launch(fake: _FakeManager) -> None:
    row = _issue_row()
    result = UPDATE_BRANCH.run(_ctx(row, options=HubOptions(no_launch=True)), row)
    assert result.ok is False
    assert "--no-launch" in result.message
    assert not fake.calls


def test_run_without_applicable_row_updates_nothing(fake: _FakeManager) -> None:
    row = _issue_row(pr=_pr(mergeable_state="clean"))
    result = UPDATE_BRANCH.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "nothing to update"
    assert UPDATE_BRANCH.run(_ctx(row), None).ok is False
    assert not fake.calls


# ------------------------------------------------------------------ confirm


def test_confirm_names_base_branch_and_pr() -> None:
    assert UPDATE_BRANCH.confirm is not None
    text = UPDATE_BRANCH.confirm(_issue_row())
    assert text is not None
    assert "main" in text
    assert "PR #7" in text


def test_confirm_without_base_branch() -> None:
    assert UPDATE_BRANCH.confirm is not None
    text = UPDATE_BRANCH.confirm(_pr_row(pr=_pr(base_branch=None)))
    assert text is not None
    assert "its base branch" in text


# ------------------------------------------------------------- registration


def test_registered_after_start_review_follow_up() -> None:
    assert UPDATE_BRANCH in ACTIONS
    assert UPDATE_BRANCH.order == 77
    assert [action.order for action in ACTIONS].count(77) == 1
    ids = [action.id for action in ACTIONS]
    assert ids.index("update_branch") == ids.index("start_review_follow_up") + 1
    assert UPDATE_BRANCH.long_running is False
    assert UPDATE_BRANCH.scope == "row"
