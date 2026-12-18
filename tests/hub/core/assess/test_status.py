"""Tests for hub.core.assess.status: ``StatusContributor``."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from mcp_coder.config.label_config import IgnoreLabel
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.status import (
    ASSIGNEES,
    IGNORED_STATUS,
    LABELS,
    NO_STATUS_REASON,
    StatusContributor,
    assignee_names,
    is_status_reason,
)
from mcp_coder.hub.core.memory import PendingLabel, RowMemory
from mcp_coder.hub.core.model import AssessContext, Attention
from tests.hub.builders import (
    DEFAULT_REPO,
    make_catalogue,
    make_context,
    make_issue,
    make_row_facts,
)

S02 = "status-02:awaiting-planning"
S04 = "status-04:plan-review"


def _draft(
    labels: Sequence[str] = (),
    *,
    assignees: Sequence[str] = (),
    ctx: AssessContext | None = None,
) -> RowDraft:
    draft = RowDraft()
    facts = make_row_facts(make_issue(1, labels=labels, assignees=assignees))
    StatusContributor().contribute(facts, ctx or make_context(), draft)
    return draft


def test_contributor_spec() -> None:
    contributor = StatusContributor()
    assert (contributor.name, contributor.order) == ("status", 100)


def test_single_known_label() -> None:
    draft = _draft(["bug", S02])
    assert draft.status_labels == (S02,)
    assert draft.status == make_catalogue().status(S02)
    assert draft.category == "bot_pickup"
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons


def test_pending_label_overrides_cached_labels() -> None:
    ctx = make_context(
        memory={(DEFAULT_REPO, 1): RowMemory(pending_label=PendingLabel(S04))}
    )
    draft = _draft([S02], ctx=ctx)
    assert draft.status_labels == (S04,)
    assert draft.status is not None
    assert draft.status.name == S04
    assert draft.category == "human_action"


def test_two_status_labels() -> None:
    draft = _draft([S02, S04])
    assert draft.status is None
    assert draft.category is None
    assert draft.status_labels == (S02, S04)
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == [f"2+ status labels: {S02}, {S04}"]


def test_unknown_status_label() -> None:
    draft = _draft(["status-99:mystery"])
    assert draft.status is None
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == ["unknown status label status-99:mystery"]


def test_no_status_label_is_yellow() -> None:
    draft = _draft(["bug"])
    assert draft.status is None
    assert draft.status_labels == ()
    assert draft.attention is Attention.YELLOW
    assert draft.attention_reasons == [NO_STATUS_REASON]


def test_no_status_label_reason_is_not_a_status_reason() -> None:
    assert not is_status_reason(NO_STATUS_REASON)


def test_no_status_label_on_a_context_row_has_no_reason() -> None:
    draft = RowDraft(context=True)
    facts = make_row_facts(make_issue(1, labels=["bug"]))
    StatusContributor().contribute(facts, make_context(), draft)
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons


def test_no_status_label_on_a_closed_issue_has_no_reason() -> None:
    draft = RowDraft()
    facts = make_row_facts(make_issue(1, labels=["bug"], state="closed"))
    StatusContributor().contribute(facts, make_context(), draft)
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons


def test_no_status_label_with_an_ignore_status_label_has_no_reason() -> None:
    draft = _draft(["Epic"])
    assert draft.attention is Attention.NONE
    assert NO_STATUS_REASON not in draft.attention_reasons


@pytest.mark.parametrize(
    ("me", "assignees", "assignment"),
    [
        ("me", ["other", "ME"], "me"),
        ("me", ["other"], "other"),
        (None, ["me"], "other"),
        ("me", [], "none"),
    ],
)
def test_assignment(me: str | None, assignees: list[str], assignment: str) -> None:
    draft = _draft([S04], assignees=assignees, ctx=make_context(me=me))
    assert draft.assignment == assignment


@pytest.mark.parametrize(
    ("me", "assignees", "names"),
    [
        ("alice", ["Alice", "bob"], ("me", "bob")),
        ("alice", ["bob"], ("bob",)),
        (None, ["bob"], ("bob",)),
        ("alice", [], ()),
    ],
    ids=["me", "other", "no_me", "none"],
)
def test_assignee_names(
    me: str | None, assignees: list[str], names: tuple[str, ...]
) -> None:
    assert assignee_names(assignees, me) == names


@pytest.mark.parametrize(
    ("assignees", "names"),
    [(["Alice", "bob"], ("me", "bob")), (["bob"], ("bob",)), ([], ())],
    ids=["me", "other", "none"],
)
def test_assignees_cell(assignees: list[str], names: tuple[str, ...]) -> None:
    draft = _draft([S04], assignees=assignees, ctx=make_context(me="alice"))
    assert draft.cells[ASSIGNEES.name] == names


def test_ignore_status_label_leaves_the_status_empty() -> None:
    draft = _draft(["Epic", S04])
    assert draft.status is None
    assert draft.category is None
    assert draft.status_labels == ()
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons
    assert draft.cells[IGNORED_STATUS.name] == IgnoreLabel(
        name="Epic",
        color="d4c5f9",
        description="Epic",
        epic=True,
        ignore_status=True,
    )


def test_ignore_status_label_with_two_status_labels_is_not_dark_red() -> None:
    draft = _draft(["Epic", S02, S04])
    assert draft.status is None
    assert draft.status_labels == ()
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons


def test_ignore_status_label_ignores_the_pending_label() -> None:
    ctx = make_context(
        memory={(DEFAULT_REPO, 1): RowMemory(pending_label=PendingLabel(S04))}
    )
    draft = _draft(["Epic", S02], ctx=ctx)
    assert draft.status is None
    assert draft.status_labels == ()
    assert IGNORED_STATUS.name in draft.cells


def test_ignore_status_label_keeps_the_assignment() -> None:
    draft = _draft(["Epic"], assignees=["Me", "bob"], ctx=make_context(me="me"))
    assert draft.assignment == "me"
    assert draft.cells[ASSIGNEES.name] == ("me", "bob")


def test_label_without_ignore_status_keeps_the_status() -> None:
    draft = _draft(["Overview", S04])
    assert draft.status is not None
    assert draft.status.name == S04
    assert IGNORED_STATUS.name not in draft.cells


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (["hub", S02, "bug"], ("hub", "bug")),
        ([S02], ()),
        ([], ()),
    ],
    ids=["mixed", "status_only", "none"],
)
def test_labels_cell_drops_status_labels(
    labels: list[str], expected: tuple[str, ...]
) -> None:
    assert _draft(labels).cells[LABELS.name] == expected


def test_labels_cell_uses_cached_labels_not_pending() -> None:
    ctx = make_context(
        memory={(DEFAULT_REPO, 1): RowMemory(pending_label=PendingLabel(S04))}
    )
    assert _draft(["bug", S02], ctx=ctx).cells[LABELS.name] == ("bug",)
