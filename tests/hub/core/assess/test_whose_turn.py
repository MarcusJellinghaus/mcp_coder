"""Tests for hub.core.assess.whose_turn: the label rule as a ``WHOSE_TURN`` cell.

Uses the bundled ``labels.json``: the rule must follow its categories and
``bots_follow_up`` flags, as the old watcher's ``decide`` does.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.whose_turn import (
    WHOSE_TURN,
    WhoseTurn,
    WhoseTurnContributor,
    whose_turn,
)
from mcp_coder.hub.core.labels import LabelCatalogue, load_label_catalogue
from mcp_coder.hub.core.memory import PendingLabel, RowMemory
from mcp_coder.hub.core.model import AssessContext, Fact, PartKey, RowFacts
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.session_fixtures import make_assessment, make_session

KEY = (DEFAULT_REPO, 1)
S06 = "status-06:implementing"
S07 = "status-07:code-review"
S10 = "status-10:pr-created"
S99 = "status-99:merged"
UNKNOWN = "status-42:unknown"
CATALOGUE: LabelCatalogue = load_label_catalogue()
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}

OPEN_PR = PrHealth(issue_number=1, branch="1-x", branch_status="linked", pr_number=7)
NO_PR = PrHealth(issue_number=1, branch="1-x", branch_status="linked")
NO_PR_CI_FLAGS = PrHealth(
    issue_number=1,
    branch="1-x",
    branch_status="linked",
    ci_status="completed",
    ci_conclusion="failure",
    mergeable_state="dirty",
)
AMBIGUOUS = PrHealth(issue_number=1, branch_status="ambiguous")


def _context(**overrides: Any) -> AssessContext:
    return make_context(labels=CATALOGUE, **overrides)


@pytest.mark.parametrize(
    ("labels", "ignore", "pr", "expected"),
    [
        ([S06], [], None, WhoseTurn("keep_watching", (S06,))),
        ([S07], [], None, WhoseTurn("your_turn", (S07,))),
        ([S06, S07], [], None, WhoseTurn("your_turn", (S06, S07))),
        ([], [], None, WhoseTurn("your_turn", ())),
        ([UNKNOWN], [], None, WhoseTurn("your_turn", (UNKNOWN,))),
        ([S06], ["Blocked"], None, WhoseTurn("your_turn", (S06,), ("Blocked",))),
        ([S99], [], None, WhoseTurn("done", (S99,))),
        ([S07, S99], [], None, WhoseTurn("done", (S99,))),
        ([S10], [], None, WhoseTurn("keep_watching", (S10,))),
        ([S10], [], OPEN_PR, WhoseTurn("keep_watching", (S10,))),
        (
            [S10],
            [],
            NO_PR,
            WhoseTurn("your_turn", (S10,), pr_reason="no_open_pr"),
        ),
        (
            [S10],
            [],
            NO_PR_CI_FLAGS,
            WhoseTurn("your_turn", (S10,), pr_reason="no_open_pr"),
        ),
        (
            [S10],
            [],
            AMBIGUOUS,
            WhoseTurn("your_turn", (S10,), pr_reason="lookup_ambiguous"),
        ),
        ([S06], [], NO_PR, WhoseTurn("keep_watching", (S06,))),
    ],
    ids=[
        "bot busy",
        "human",
        "two labels WX-02",
        "no label WX-03",
        "unknown label WX-04",
        "ignore label WX-01",
        "merged",
        "merged among several",
        "follow-up without PR fact WX-08",
        "follow-up with open PR",
        "follow-up no open PR WX-22",
        "follow-up no open PR with CI flags WX-22",
        "follow-up ambiguous lookup WX-30",
        "PR fact ignored for a non-follow-up label",
    ],
)
def test_whose_turn(
    labels: Sequence[str],
    ignore: Sequence[str],
    pr: PrHealth | None,
    expected: WhoseTurn,
) -> None:
    assert whose_turn(labels, ignore, CATALOGUE, pr) == expected


def _facts(
    labels: Sequence[str],
    *,
    blocked_by_open: int = 0,
    assignees: Sequence[str] = (),
    parts: Mapping[str, Fact[Any]] | None = None,
) -> RowFacts:
    issue = make_issue(1, labels=labels, assignees=assignees)
    issue["blocked_by_open"] = blocked_by_open
    return make_row_facts(issue, parts=parts)


def _cell(facts: RowFacts, ctx: AssessContext | None = None) -> WhoseTurn | None:
    draft = RowDraft()
    WhoseTurnContributor().contribute(facts, ctx or _context(), draft)
    value = draft.cells.get(WHOSE_TURN.name)
    assert value is None or isinstance(value, WhoseTurn)
    return value


def _row_cell(
    facts: RowFacts, selected_by: tuple[str, ...], ctx: AssessContext | None = None
) -> WhoseTurn | None:
    row = assess_row(
        facts,
        ctx or _context(global_facts=SUMMARY_OK),
        CONTRIBUTORS,
        selected_by=selected_by,
        stale=frozenset(),
    )
    return row.cells.get(WHOSE_TURN)


def test_contributor_spec() -> None:
    contributor = WhoseTurnContributor()
    assert (contributor.name, contributor.order) == ("whose_turn", 160)


def test_ignore_label_as_written() -> None:
    assert _cell(_facts(["BLOCKED", S06])) == WhoseTurn(
        "your_turn", (S06,), ("BLOCKED",)
    )


def test_open_blocker() -> None:
    assert _cell(_facts([S06], blocked_by_open=1)) == WhoseTurn(
        "your_turn", (S06,), ("blocked by dependency",)
    )


def test_ignore_labels_then_blocker() -> None:
    cell = _cell(_facts(["wait", S06], blocked_by_open=2))
    assert cell is not None
    assert cell.ignore == ("wait", "blocked by dependency")


def test_reads_the_pr_fact() -> None:
    cell = _cell(_facts([S10], parts={PR.name: Fact(NO_PR, NOW)}))
    assert cell == WhoseTurn("your_turn", (S10,), pr_reason="no_open_pr")


def test_pr_fact_without_value_counts_as_none() -> None:
    fact: Fact[Any] = Fact(None, NOW, error="lookup failed")
    assert _cell(_facts([S10], parts={PR.name: fact})) == WhoseTurn(
        "keep_watching", (S10,)
    )


def test_context_row_with_ignore_status_label() -> None:
    """WX-05: an ``ignore_status`` label empties the status, not the cell's labels."""
    cell = _row_cell(_facts(["Overview", S10]), selected_by=("other",))
    assert cell == WhoseTurn("your_turn", (S10,), ("Overview",))


def test_assigned_to_someone_else_does_not_change_the_cell() -> None:
    """WX-06: assignment is not part of the label rule."""
    mine = _row_cell(_facts([S06]), selected_by=("active",))
    theirs = _row_cell(_facts([S06], assignees=["someone"]), selected_by=("active",))
    assert mine == theirs == WhoseTurn("keep_watching", (S06,))


def test_live_session_does_not_change_the_cell() -> None:
    """WX-07: a VSCodeClaude session is not part of the label rule."""
    folder = "C:/w/repo_1"
    part = SessionPart(make_session(1, folder=folder), make_assessment(folder), False)
    facts = _facts([S07], parts={SESSIONS.name: Fact((part,), NOW)})
    assert _row_cell(facts, selected_by=("active",)) == WhoseTurn("your_turn", (S07,))


def test_pending_log_label_does_not_change_labels() -> None:
    ctx = _context(
        memory={KEY: RowMemory(pending_label=PendingLabel(S07))},
        global_facts=SUMMARY_OK,
    )
    cell = _row_cell(_facts([S06]), selected_by=("active",), ctx=ctx)
    assert cell == WhoseTurn("keep_watching", (S06,))
