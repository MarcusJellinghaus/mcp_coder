"""Tests for hub.core.actions.comments_handled: Mark comments handled."""

from __future__ import annotations

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext, applicable_actions
from mcp_coder.hub.core.actions.comments_handled import MARK_COMMENTS_HANDLED
from mcp_coder.hub.core.model import RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import make_registry, make_row, make_snapshot

PR_KEY = ("owner/repo", 42)
ISSUE_KEY = ("owner/repo", 1)


def test_applies_on_a_pr_row() -> None:
    row = make_row(key=PR_KEY, kind="pr")
    assert MARK_COMMENTS_HANDLED.applies(row, None, make_snapshot(rows=[row])) is True


def test_does_not_apply_on_an_issue_row() -> None:
    row = make_row(key=ISSUE_KEY)
    assert row.kind != "pr"
    assert MARK_COMMENTS_HANDLED.applies(row, None, make_snapshot(rows=[row])) is False


def test_does_not_apply_without_a_row() -> None:
    assert MARK_COMMENTS_HANDLED.applies(None, None, make_snapshot()) is False


def test_run_is_an_ok_no_op() -> None:
    row = make_row(key=PR_KEY, kind="pr")
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(rows=[row]),
        repo=None,
    )
    assert MARK_COMMENTS_HANDLED.run(ctx, row) == ActionResult(ok=True)


def test_is_a_registered_row_action() -> None:
    assert MARK_COMMENTS_HANDLED in ACTIONS
    assert MARK_COMMENTS_HANDLED.id == "mark_comments_handled"
    assert MARK_COMMENTS_HANDLED.label == "Mark comments handled"
    assert MARK_COMMENTS_HANDLED.order == 135
    assert MARK_COMMENTS_HANDLED.scope == "row"
    assert MARK_COMMENTS_HANDLED.busy_label is None
    assert MARK_COMMENTS_HANDLED.confirm is None


def test_row_menu_lists_it_on_pr_rows_only() -> None:
    pr_row = make_row(key=PR_KEY, kind="pr")
    issue_row = make_row(key=ISSUE_KEY)
    snapshot = make_snapshot(rows=[pr_row, issue_row])

    def ids(row: RowView) -> list[str]:
        actions = applicable_actions(
            ACTIONS, row=row, repo=None, snapshot=snapshot, scope="row"
        )
        return [a.id for a in actions]

    assert "mark_comments_handled" in ids(pr_row)
    assert "mark_comments_handled" not in ids(issue_row)
