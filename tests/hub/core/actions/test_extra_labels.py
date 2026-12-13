"""Tests for hub.core.actions.extra_labels: the Also show labels… dialog input."""

from __future__ import annotations

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.extra_labels import (
    EXTRA_LABELS_DIALOG,
    ExtraLabelsPayload,
    label_choices,
)
from mcp_coder.hub.core.actions.favourites import ADD_FAVOURITE_DIALOG
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import make_issue, make_registry, make_snapshot


def test_label_choices_leaves_out_status_labels() -> None:
    issues = [make_issue(1, labels=("status-01:created", "bug"))]
    assert label_choices(issues, []) == ("bug",)


def test_label_choices_dedupes_casefolded_and_sorts_casefolded() -> None:
    issues = [
        make_issue(1, labels=("hub", "Bug")),
        make_issue(2, labels=("bug", "docs", "HUB")),
    ]
    assert label_choices(issues, []) == ("Bug", "docs", "hub")


def test_label_choices_lists_a_saved_label_no_issue_carries() -> None:
    issues = [make_issue(1, labels=("docs",))]
    assert label_choices(issues, ["wontfix"]) == ("docs", "wontfix")


def test_label_choices_saved_spelling_wins() -> None:
    issues = [make_issue(1, labels=("bug",))]
    assert label_choices(issues, ["BUG"]) == ("BUG",)


def test_label_choices_without_issues_or_saved_is_empty() -> None:
    assert label_choices([], []) == ()


def test_extra_labels_dialog_is_a_registered_global_action() -> None:
    assert EXTRA_LABELS_DIALOG in ACTIONS
    assert ACTIONS.index(EXTRA_LABELS_DIALOG) == ACTIONS.index(ADD_FAVOURITE_DIALOG) + 1
    assert ACTIONS[-1] is HISTORY
    assert EXTRA_LABELS_DIALOG.id == "extra_labels_dialog"
    assert EXTRA_LABELS_DIALOG.label == "Also show labels…"
    assert EXTRA_LABELS_DIALOG.order == 65
    assert EXTRA_LABELS_DIALOG.scope == "global"
    assert EXTRA_LABELS_DIALOG.busy_label is None
    assert EXTRA_LABELS_DIALOG.applies(None, None, make_snapshot()) is True


def test_extra_labels_dialog_payload_offers_labels_and_saved_choice() -> None:
    issues = {
        ("owner/repo", 1): make_issue(1, labels=("status-03:planning", "hub")),
        ("owner/repo", 2): make_issue(2, labels=("docs", "bug")),
    }
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({"view": {"extra_labels": ["bug", "Bug", 7]}}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(issues=issues),
        repo=None,
    )
    result = EXTRA_LABELS_DIALOG.run(ctx, None)
    assert result == ActionResult(
        ok=True,
        payload=ExtraLabelsPayload(labels=("bug", "docs", "hub"), chosen=("bug",)),
    )
