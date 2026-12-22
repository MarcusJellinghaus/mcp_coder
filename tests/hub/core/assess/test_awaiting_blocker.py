"""Tests for hub.core.assess.awaiting_blocker: ``AwaitingBlockerContributor``."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, cast

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.awaiting_blocker import AwaitingBlockerContributor
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.next_action import REANALYSIS_WHY
from mcp_coder.hub.core.model import Fact, IssueKey, LinkIndex, PartKey, RowView
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG
from tests.hub.session_fixtures import make_assessment, make_session

S01B = "status-01b:analysed-awaiting-blocker"
S04 = "status-04:plan-review"
STEP = "/issue_analyse_supervisor"
KEY: IssueKey = (DEFAULT_REPO, 1)
OTHER_REPO = "owner/other"
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}
YOUR_TURN = f"your turn: {STEP}"


def _catalogue() -> LabelCatalogue:
    """Fixture catalogue with ``status-01b`` session-eligible, as in labels.json."""
    config = copy.deepcopy(CATALOGUE_CONFIG)
    for entry in config["workflow_labels"]:
        if entry["name"] == S01B:
            entry["vscodeclaude"] = {
                "emoji": "x",
                "display_name": "X",
                "stage_short": "x",
                "commands": [STEP],
            }
    return catalogue_from_config(config)


CATALOGUE = _catalogue()


def _ref(repo: str, number: int, state: str) -> dict[str, Any]:
    return {"repo_full_name": repo, "number": number, "state": state}


def _issue(
    labels: Sequence[str] = (S01B,),
    assignees: Sequence[str] = ("me",),
    open_count: int | None = 1,
    refs: list[dict[str, Any]] | None = None,
) -> IssueData:
    data: dict[str, Any] = dict(make_issue(1, labels=labels, assignees=assignees))
    data["blocked_by_open"] = open_count
    if refs is not None:
        data["blocked_by"] = refs
    return cast(IssueData, data)


def _create_row() -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder=None,
        kind="create",
        status=S01B,
        git="-",
        vscode="-",
        action="-> Create and start",
    )


def _session_row() -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder="C:/w/repo_1",
        kind=SessionAction.KEEP_ACTIVE,
        status=S01B,
        git="Clean",
        vscode="Running (title)",
        action="(active)",
    )


def _part(tbd: bool = False) -> SessionPart:
    folder = "C:/w/repo_1"
    return SessionPart(make_session(1, folder=folder), make_assessment(folder), tbd)


@dataclass(frozen=True)
class Case:
    """One table row: the issue, the context around it and what the row shows."""

    issue: IssueData
    next_action: str
    open_blockers: tuple[IssueKey, ...] = ()
    status_row: StatusRow | None = None
    sessions: Fact[tuple[SessionPart, ...]] | None = None
    selected_by: tuple[str, ...] = ("active",)
    why: str | None = None
    """The contributor's why-line; ``None`` means it adds none."""
    why_also: tuple[str, ...] = field(default_factory=tuple)
    """Other why-lines that must still be present."""
    reanalysis: bool = False
    """The held row carries the ``re-analysis once it closes`` why-line."""


def _row(case: Case) -> RowView:
    links = LinkIndex(
        open_blockers={KEY: case.open_blockers} if case.open_blockers else {}
    )
    ctx = make_context(
        labels=CATALOGUE,
        links=links,
        status_rows={KEY: case.status_row} if case.status_row is not None else {},
        global_facts=SUMMARY_OK,
    )
    parts = {SESSIONS.name: case.sessions} if case.sessions is not None else {}
    return assess_row(
        make_row_facts(case.issue, parts=parts),
        ctx,
        CONTRIBUTORS,
        selected_by=case.selected_by,
        stale=frozenset(),
    )


OPEN_2 = [_ref(DEFAULT_REPO, 2, "open")]
CLOSED_2 = [_ref(DEFAULT_REPO, 2, "closed")]

CASES = [
    pytest.param(
        Case(
            _issue(refs=OPEN_2),
            "on hold: blocked by #2",
            open_blockers=((DEFAULT_REPO, 2),),
            reanalysis=True,
        ),
        id="native_blocker",
    ),
    pytest.param(
        Case(_issue(labels=(S01B, "wait"), open_count=0), "on hold: label wait"),
        id="ignore_label_only",
    ),
    pytest.param(
        Case(
            _issue(labels=(S01B, "wait"), refs=OPEN_2),
            "on hold: blocked by #2",
            open_blockers=((DEFAULT_REPO, 2),),
            why_also=("held: wait — Waiting",),
            reanalysis=True,
        ),
        id="both",
    ),
    pytest.param(
        Case(
            _issue(refs=[_ref(OTHER_REPO, 5, "open")]),
            "on hold: blocked by #5 (owner/other)",
            open_blockers=((OTHER_REPO, 5),),
            reanalysis=True,
        ),
        id="cross_repo",
    ),
    pytest.param(
        Case(
            _issue(open_count=0),
            YOUR_TURN,
            status_row=_create_row(),
            why="blocker released — re-analysis",
        ),
        id="no_hold",
    ),
    pytest.param(
        Case(_issue(labels=(S04,)), "on hold: blocked by 1"),
        id="not_01b",
    ),
    pytest.param(
        Case(
            _issue(open_count=0, refs=CLOSED_2),
            YOUR_TURN,
            status_row=_create_row(),
            why="blocker #2 closed — re-analysis",
        ),
        id="closed_not_planned",
    ),
    pytest.param(
        Case(
            _issue(refs=OPEN_2),
            "continue in VS Code",
            open_blockers=((DEFAULT_REPO, 2),),
            status_row=_session_row(),
            sessions=Fact((_part(),), NOW),
        ),
        id="session_present",
    ),
    pytest.param(
        Case(
            _issue(refs=OPEN_2),
            "on hold: blocked by #2",
            open_blockers=((DEFAULT_REPO, 2),),
            sessions=Fact((_part(tbd=True),), NOW),
            reanalysis=True,
        ),
        id="tbd_session_only",
    ),
    pytest.param(
        Case(
            _issue(refs=OPEN_2),
            "retrying — see tooltip",
            open_blockers=((DEFAULT_REPO, 2),),
            sessions=Fact((), NOW, error="locked"),
            why_also=("sessions error: locked",),
        ),
        id="sessions_error",
    ),
    pytest.param(
        Case(
            _issue(refs=OPEN_2),
            "",
            open_blockers=((DEFAULT_REPO, 2),),
            selected_by=("groups",),
        ),
        id="context_row",
    ),
    pytest.param(
        Case(
            _issue(
                open_count=5,
                refs=[_ref(DEFAULT_REPO, n, "open") for n in range(2, 7)],
            ),
            "on hold: blocked by #2, #3, #4 +2",
            open_blockers=tuple((DEFAULT_REPO, n) for n in range(2, 7)),
            reanalysis=True,
        ),
        id="more_than_3",
    ),
    pytest.param(
        Case(
            _issue(open_count=3, refs=OPEN_2),
            "on hold: blocked by #2 +2",
            open_blockers=((DEFAULT_REPO, 2),),
            why_also=("held: +2 more",),
            reanalysis=True,
        ),
        id="count_exceeds_refs",
    ),
    pytest.param(
        Case(
            _issue(
                open_count=2,
                refs=[_ref(DEFAULT_REPO, 2, "closed"), _ref(DEFAULT_REPO, 3, "closed")],
            ),
            "on hold: blocked by 2",
            reanalysis=True,
        ),
        id="refs_closed_count_positive",
    ),
    pytest.param(
        Case(
            _issue(
                open_count=0,
                refs=[_ref(DEFAULT_REPO, 2, "closed"), _ref(DEFAULT_REPO, 3, "closed")],
            ),
            YOUR_TURN,
            status_row=_create_row(),
            why="blocker #2, #3 closed — re-analysis",
        ),
        id="released_me_closed",
    ),
    pytest.param(
        Case(
            _issue(open_count=0, refs=[_ref(OTHER_REPO, 5, "closed")]),
            YOUR_TURN,
            status_row=_create_row(),
            why="blocker #5 (owner/other) closed — re-analysis",
        ),
        id="released_me_cross_repo",
    ),
    pytest.param(
        Case(
            _issue(open_count=0, refs=[]),
            YOUR_TURN,
            why="blocker released — re-analysis",
        ),
        id="released_me_cleared",
    ),
    pytest.param(
        Case(
            _issue(assignees=(), open_count=0),
            "assign to a human",
            why="assign to re-analyse",
        ),
        id="released_unassigned",
    ),
    pytest.param(
        Case(_issue(assignees=("other",), open_count=0), "waiting for @other"),
        id="released_other",
    ),
    pytest.param(
        Case(_issue(open_count=None), YOUR_TURN),
        id="count_none",
    ),
]


@pytest.mark.parametrize("case", CASES)
def test_awaiting_blocker_rows(case: Case) -> None:
    row = _row(case)
    assert row.next_action == case.next_action
    own_lines = [
        line for line in row.why if "re-analys" in line and line != REANALYSIS_WHY
    ]
    assert own_lines == ([case.why] if case.why is not None else [])
    assert (REANALYSIS_WHY in row.why) is case.reanalysis
    for line in case.why_also:
        assert line in row.why


def test_contributor_spec() -> None:
    contributor = AwaitingBlockerContributor()
    assert (contributor.name, contributor.order) == ("awaiting_blocker", 320)
