"""Tests for hub.core.pr_rows: next action, cells, favourites and ordering of PR rows."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.hub.core.assess.next_action import TURN_CELL, TURN_ME, TURN_OTHERS
from mcp_coder.hub.core.assess.pr_cell import (
    DRAFT_FLAG,
    PR_CELL,
    PR_NO_LAUNCH,
    PR_SAME_REPO,
    PrCell,
    PrFlag,
)
from mcp_coder.hub.core.assess.status import ASSIGNEES
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import AssessContext, Attention, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.pr_rows import (
    FOR_ISSUES,
    PR_AUTHOR,
    PR_ROW_RED_REASON,
    WAITING_RANK,
    build_pr_rows,
    pr_next_action,
    pr_turn,
)
from mcp_coder.hub.core.repos import RepoRef
from mcp_coder.hub.core.rows.favourites import LOCAL_FAVOURITES
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import UNLINKED_PRS, OpenPrs, PrRowData
from mcp_coder.mcp_workspace_github import ConversationCommentData, OpenPullRequest
from mcp_coder.workflows.pr_health.assess import PrHealth, assess_open_pr
from tests.hub.builders import (
    DEFAULT_REPO,
    make_context,
    make_registry,
    make_repo_ref,
    make_row,
)

REF = make_repo_ref("repo")
SHOWN: dict[str, RepoRef] = {REF.full_name.casefold(): REF}

GREEN = PrHealth(
    issue_number=None,
    branch="fix-x",
    branch_status="linked",
    pr_number=7,
    pr_author="alice",
    head_sha="abc123",
    draft=False,
    base_branch="main",
    mergeable_state="clean",
    ci_status="completed",
    ci_conclusion="success",
    author_trusted=True,
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
    untrusted_feedback=(),
)
"""A merge-ready PR health."""

CONFLICT = replace(GREEN, mergeable_state="dirty")
CI_FAILED = replace(GREEN, ci_conclusion="failure")
OPEN = replace(GREEN, ci_status="in_progress", ci_conclusion=None)
"""Not merge-ready (CI running), no conflict, CI not failed."""
APPROVED = replace(OPEN, approved=True)


def _data(number: int = 7, **overrides: Any) -> PrRowData:
    values: dict[str, Any] = {
        "key": (DEFAULT_REPO, number),
        "title": f"PR {number}",
        "url": f"https://github.com/{DEFAULT_REPO}/pull/{number}",
        "author": "alice",
        "assignees": (),
        "draft": False,
        "head_branch": f"fix-{number}",
        "selected_by": (UNLINKED_PRS,),
        "for_issues": (),
        "health": None,
        "error": None,
    }
    values.update(overrides)
    return PrRowData(**values)


def _ctx(favourites: tuple[str, ...] = (), **overrides: Any) -> AssessContext:
    settings = Settings({"favourites": {"local": list(favourites)}})
    return make_context(settings=settings, **overrides)


def _build(
    *rows: PrRowData, ctx: AssessContext | None = None, **kwargs: Any
) -> list[RowView]:
    return build_pr_rows(OpenPrs(tuple(rows), {}), ctx or _ctx(), SHOWN, **kwargs)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (_data(health=CONFLICT), (0, "resolve conflict")),
        (
            _data(health=replace(CONFLICT, ci_conclusion="failure")),
            (0, "resolve conflict"),
        ),
        (_data(health=CI_FAILED), (1, "fix CI")),
        (_data(health=GREEN), (2, "merge")),
        (_data(health=OPEN), (3, "review")),
        (_data(health=None), (3, "review")),
        (_data(health=APPROVED), (4, "waiting for @alice")),
        (_data(health=OPEN, author="me"), (4, "waiting for @me")),
        (_data(health=OPEN, author="ME"), (4, "waiting for @ME")),
        (_data(health=None, author="me"), (4, "waiting for @me")),
        (_data(health=APPROVED, author=None), (4, "waiting for author")),
    ],
)
def test_pr_next_action_precedence(data: PrRowData, expected: tuple[int, str]) -> None:
    """Conflict beats failing CI beats merge-ready beats review beats waiting."""
    assert pr_next_action(data, "me") == expected


@pytest.mark.parametrize(
    ("health", "text"),
    [
        (CONFLICT, "resolve conflict"),
        (CI_FAILED, "fix CI"),
        (GREEN, "merge"),
        (OPEN, "review"),
        (APPROVED, "waiting for @alice"),
    ],
)
def test_built_row_carries_next_action(health: PrHealth, text: str) -> None:
    """The built row's ``next_action`` is the precedence text."""
    (row,) = _build(_data(health=health))
    assert row.next_action == text


def test_rows_sorted_by_rank_then_number() -> None:
    """Rows come ordered by Next Action rank, then PR number."""
    rows = _build(
        _data(9, health=OPEN),
        _data(3, health=APPROVED),
        _data(8, health=CONFLICT),
        _data(2, health=OPEN),
        _data(5, health=GREEN),
    )
    assert [row.key[1] for row in rows] == [8, 5, 2, 9, 3]
    assert [row.priority for row in rows] == [(0, 8), (2, 5), (3, 2), (3, 9), (4, 3)]


@pytest.mark.parametrize(
    ("selected_by", "favourites", "expected"),
    [
        ((UNLINKED_PRS,), ("owner/repo#7",), (UNLINKED_PRS, LOCAL_FAVOURITES)),
        ((UNLINKED_PRS,), ("OWNER/Repo#7",), (UNLINKED_PRS, LOCAL_FAVOURITES)),
        ((UNLINKED_PRS,), ("owner/repo#8",), (UNLINKED_PRS,)),
        ((), ("owner/repo#7",), (LOCAL_FAVOURITES,)),
        ((), (), None),
    ],
)
def test_favourites_from_settings(
    selected_by: tuple[str, ...],
    favourites: tuple[str, ...],
    expected: tuple[str, ...] | None,
) -> None:
    """``local_favourites`` comes from the current settings; no selector = no row."""
    rows = _build(_data(selected_by=selected_by), ctx=_ctx(favourites))
    if expected is None:
        assert not rows
    else:
        assert [row.selected_by for row in rows] == [expected]


def test_pr_cell_with_health() -> None:
    """The cell carries the health flags and merge-ready."""
    (row,) = _build(_data(health=GREEN, head_branch="fix-x"))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.number == 7
    assert cell.url == f"https://github.com/{DEFAULT_REPO}/pull/7"
    assert cell.branch == "fix-x"
    assert cell.head_sha == "abc123"
    assert cell.base_branch == "main"
    assert cell.merge_ready is True
    assert cell.flags == (PrFlag("CI passed", "CI runs on the head: success"),)

    (row,) = _build(_data(health=replace(CI_FAILED, draft=True), draft=True))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert [flag.text for flag in cell.flags] == ["CI failing", "draft"]
    assert cell.merge_ready is False
    assert cell.draft is True


def test_pr_cell_draft_flag_shown_once() -> None:
    """A draft PR with a draft health shows the draft flag once."""
    (row,) = _build(_data(health=replace(OPEN, draft=True), draft=True))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.flags.count(DRAFT_FLAG) == 1


@pytest.mark.parametrize("fresh_draft", [True, False])
def test_pr_cell_draft_follows_pr_list_over_cached_health(fresh_draft: bool) -> None:
    """Cached health and the fresh PR list disagree: flag, cell and merge-ready follow the list."""
    health = replace(GREEN, draft=not fresh_draft)
    (row,) = _build(_data(health=health, draft=fresh_draft))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.draft is fresh_draft
    assert (DRAFT_FLAG in cell.flags) is fresh_draft
    assert cell.merge_ready is not fresh_draft


def test_pr_cell_has_no_auto_merge_flag() -> None:
    """The repo's ``auto_merge`` gives no flag."""
    ref = replace(REF, auto_merge=True)
    rows = build_pr_rows(
        OpenPrs((_data(health=GREEN),), {}),
        _ctx(),
        {ref.full_name.casefold(): ref},
    )
    cell = rows[0].cells.get(PR_CELL)
    assert cell is not None
    assert "auto-merge" not in [flag.text for flag in cell.flags]


def test_pr_cell_carries_mergeable_state_only() -> None:
    """A PR-row cell has the mergeable state; no escalation target, bot off."""
    (row,) = _build(_data(health=CONFLICT))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.mergeable_state == "dirty"
    assert cell.escalation_target is None
    assert cell.bot_on is False


def test_pr_cell_without_health() -> None:
    """Without health: number, url, branch, draft, and only the draft flag."""
    (row,) = _build(_data(draft=True))
    assert row.cells.get(PR_CELL) == PrCell(
        number=7,
        url=f"https://github.com/{DEFAULT_REPO}/pull/7",
        branch="fix-7",
        draft=True,
        flags=(DRAFT_FLAG,),
    )
    (row,) = _build(_data())
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.flags == ()


def test_attention_untrusted_author() -> None:
    """An untrusted PR author raises dark red with the issue-row text."""
    health = replace(OPEN, author_trusted=False, pr_author="mallory")
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.DARK_RED
    assert "untrusted PR author @mallory" in row.attention_reasons


def test_attention_untrusted_feedback() -> None:
    """Untrusted feedback raises dark red naming the logins."""
    items: Any = (
        {"author": "eve", "body": "x"},
        {"author": "bob", "body": "y"},
        {"author": "eve", "body": "z"},
    )
    (row,) = _build(_data(health=replace(OPEN, untrusted_feedback=items)))
    assert row.attention == Attention.DARK_RED
    assert row.attention_reasons == ("untrusted PR feedback from @eve, @bob",)


def test_attention_none_when_clean() -> None:
    """A trusted, clean PR has no attention."""
    (row,) = _build(_data(health=GREEN))
    assert row.attention == Attention.NONE
    assert row.attention_reasons == ()


@pytest.mark.parametrize(
    ("health", "problems"),
    [
        (CONFLICT, "merge conflict"),
        (CI_FAILED, "CI failing"),
        (replace(CONFLICT, ci_conclusion="failure"), "merge conflict, CI failing"),
        (replace(CI_FAILED, draft=True), "CI failing"),
    ],
)
def test_attention_red_for_conflict_or_failing_ci(
    health: PrHealth, problems: str
) -> None:
    """A conflict or failing CI turns a PR row red with one reason; drafts too."""
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.RED
    assert row.attention_reasons == (f"PR #7: {problems} — {PR_ROW_RED_REASON}",)


ALERT: Any = {"number": 1}


@pytest.mark.parametrize(
    ("health", "problems"),
    [
        (replace(GREEN, alerts=(ALERT,), alerts_final=True), "code-scanning alerts"),
        (replace(GREEN, trusted_feedback=True, trusted_threads=2), "review feedback"),
        (
            replace(GREEN, trusted_feedback=True, trusted_changes_requested=1),
            "review feedback",
        ),
        (replace(GREEN, trusted_feedback=True, trusted_comments=3), "review feedback"),
        (
            replace(CI_FAILED, alerts=(ALERT,), trusted_feedback=True),
            "CI failing, code-scanning alerts, review feedback",
        ),
    ],
)
def test_attention_red_for_review_problems(health: PrHealth, problems: str) -> None:
    """Final alerts and trusted feedback turn a PR row red, after the automated problems."""
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.RED
    assert row.attention_reasons == (f"PR #7: {problems} — {PR_ROW_RED_REASON}",)


@pytest.mark.parametrize(
    "health",
    [
        replace(GREEN, alerts=(ALERT,), alerts_final=False),
        replace(GREEN, mergeable_state="behind"),
        GREEN,
    ],
)
def test_attention_none_without_problems(health: PrHealth) -> None:
    """Alerts not final, behind base alone and a green PR give no tint."""
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.NONE
    assert row.attention_reasons == ()


def test_attention_untrusted_and_review_feedback() -> None:
    """An untrusted author plus a review problem: dark red, both reasons listed."""
    health = replace(GREEN, author_trusted=False, pr_author="mallory", alerts=(ALERT,))
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.DARK_RED
    assert row.attention_reasons == (
        "untrusted PR author @mallory",
        f"PR #7: code-scanning alerts — {PR_ROW_RED_REASON}",
    )


HANDLED_AT = "2024-01-15T00:00:00+00:00"
AFTER_HANDLED = "2024-07-01T00:00:00+00:00"

OPEN_PR: OpenPullRequest = {
    "number": 1,
    "head_branch": "1-fix",
    "head_sha": "abc123",
    "head_label": "owner:1-fix",
    "base_branch": "main",
    "updated_at": None,
    "user": "owner",
    "author_association": "OWNER",
    "draft": False,
}


def _untrusted_comment(created_at: str) -> ConversationCommentData:
    return {
        "author": "stranger",
        "body": "y",
        "id": 1,
        "created_at": created_at,
        "author_association": "NONE",
    }


def _assessed(comments: list[Any]) -> PrHealth:
    """Return the ``assess_open_pr`` health of a green PR with these comments."""
    pr_cache = MagicMock()
    pr_cache.mergeable_state.return_value = "clean"
    pr_cache.ci_status.return_value = {
        "run": {"status": "completed", "conclusion": "success"},
        "jobs": [],
    }
    pr_cache.alerts.return_value = {"alerts": [], "skipped": None, "final": True}
    pr_cache.feedback.return_value = {
        "unresolved_threads": [],
        "resolved_thread_count": 0,
        "changes_requested": [],
        "commented_reviews": [],
        "conversation_comments": comments,
        "alerts": [],
        "unavailable": {},
    }
    return assess_open_pr(
        OPEN_PR, pr_cache=pr_cache, trusted=frozenset(), handled_at=HANDLED_AT
    )


def test_untrusted_comment_ignored_end_to_end() -> None:
    """An untrusted comment newer than the handled mark changes neither tint nor flags."""
    untrusted = _untrusted_comment(AFTER_HANDLED)
    rows = [
        _build(_data(1, author="owner", health=_assessed(comments)))[0]
        for comments in ([untrusted], [])
    ]
    for row in rows:
        assert row.attention == Attention.NONE
        assert row.attention_reasons == ()
        cell = row.cells.get(PR_CELL)
        assert cell is not None
        texts = [flag.text for flag in cell.flags]
        assert "untrusted feedback" not in texts
        assert "comments" not in texts
    with_comment, without = (row.cells.get(PR_CELL) for row in rows)
    assert with_comment == without


def test_attention_red_reason_text() -> None:
    """The PR-row reason says no bot fixes it."""
    (row,) = _build(_data(health=CONFLICT))
    assert row.attention_reasons == (
        "PR #7: merge conflict — no issue, so no bot fixes it",
    )


def test_attention_none_when_only_behind() -> None:
    """Behind base gives no tint."""
    (row,) = _build(_data(health=replace(GREEN, mergeable_state="behind")))
    assert row.attention == Attention.NONE
    assert row.attention_reasons == ()


def test_attention_untrusted_and_conflict() -> None:
    """Untrusted author plus a conflict: dark red with both reasons."""
    health = replace(CONFLICT, author_trusted=False, pr_author="mallory")
    (row,) = _build(_data(health=health))
    assert row.attention == Attention.DARK_RED
    assert row.attention_reasons == (
        "untrusted PR author @mallory",
        f"PR #7: merge conflict — {PR_ROW_RED_REASON}",
    )


def test_attention_none_without_health() -> None:
    """Without a health a PR row has no attention."""
    (row,) = _build(_data())
    assert row.attention == Attention.NONE
    assert row.attention_reasons == ()


def test_row_fields_and_shown_repos() -> None:
    """Rows of repos not shown are skipped; built rows are non-context PR rows."""
    other = _data(3, key=("owner/other", 3))
    ctx = _ctx(repos=make_registry("repo", "other"))
    (row,) = _build(_data(error="PR list failed: boom"), other, ctx=ctx)
    assert row.kind == "pr"
    assert row.context is False
    assert row.key == (DEFAULT_REPO, 7)
    assert row.repo_name == "repo"
    assert row.title == "PR 7"
    assert row.url == f"https://github.com/{DEFAULT_REPO}/pull/7"
    assert row.status is None
    assert row.category is None
    assert row.held is False
    assert row.dimmed is False
    assert row.next_to_pick is False
    assert row.why == ("PR health: PR list failed: boom",)


def test_busy_and_stale() -> None:
    """``busy`` comes from the row memory; ``stale`` is passed through."""
    ctx = _ctx(memory={(DEFAULT_REPO, 7): RowMemory(busy="merging")})
    (row,) = _build(_data(), ctx=ctx, stale=frozenset({"pr_health"}))
    assert row.busy == "merging"
    assert row.stale == frozenset({"pr_health"})
    (row,) = _build(_data())
    assert row.busy is None
    assert row.stale == frozenset()


def test_no_part_builds_nothing() -> None:
    """Without the ``OPEN_PRS`` fact there are no PR rows."""
    assert not build_pr_rows(None, _ctx(), SHOWN)


def test_row_view_default_kind_is_issue() -> None:
    """Issue rows keep ``kind == "issue"`` without setting it."""
    assert make_row().kind == "issue"


def test_cells_assignees_author_for_issues() -> None:
    """Assignees show ``me`` for my login; author and ``for #N`` cells are set."""
    (row,) = _build(_data(assignees=("Me", "bob"), author="alice", for_issues=(3, 12)))
    assert row.cells.get(ASSIGNEES) == ("me", "bob")
    assert row.assignment == "me"
    assert row.cells.get(PR_AUTHOR) == "alice"
    assert row.cells.get(FOR_ISSUES) == (3, 12)

    (row,) = _build(_data(author="ME"))
    assert row.cells.get(PR_AUTHOR) == "me"
    assert row.assignment == "none"
    (row,) = _build(_data(author=None))
    assert row.cells.get(PR_AUTHOR) == ""


@pytest.mark.parametrize("same_repo", [True, False])
@pytest.mark.parametrize("no_launch", [True, False])
def test_merge_inputs_in_cells(same_repo: bool, no_launch: bool) -> None:
    """``PR_SAME_REPO`` from the data, ``PR_NO_LAUNCH`` from the options."""
    ctx = _ctx(options=HubOptions(no_launch=no_launch))
    (row,) = _build(_data(health=GREEN, same_repo=same_repo), ctx=ctx)
    assert row.cells.get(PR_SAME_REPO) is same_repo
    assert row.cells.get(PR_NO_LAUNCH) is no_launch


def test_pr_cell_carries_mergeable_state() -> None:
    """With a health the cell holds its mergeable state; without one ``None``."""
    (row,) = _build(_data(health=replace(GREEN, mergeable_state="behind")))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.mergeable_state == "behind"
    (row,) = _build(_data())
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.mergeable_state is None


def test_old_shaped_row_still_builds() -> None:
    """An empty title and a fallback url still give a row."""
    url = f"https://github.com/{DEFAULT_REPO}/pull/7"
    (row,) = _build(_data(title="", url=url, author=None))
    assert row.title == ""
    assert row.url == url
    assert row.next_action == "review"


def test_pr_cell_ci_run_url_and_notes() -> None:
    """With a health and memory the cell has the CI run url and both notes."""
    since = datetime(2026, 3, 4, 5, 6, tzinfo=UTC)
    url = "https://github.com/owner/repo/actions/runs/9"
    health = replace(CI_FAILED, ci_run_url=url, alerts_skipped=404)
    ctx = _ctx(memory={(DEFAULT_REPO, 7): RowMemory(pr_unchanged_since=since)})
    (row,) = _build(_data(health=health), ctx=ctx)
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.ci_run_url == url
    assert cell.notes == (
        "alerts not checked: code scanning off or not accessible (HTTP 404)",
        f"unchanged since {since.astimezone():%Y-%m-%d %H:%M}",
    )

    (row,) = _build(_data(health=health))
    cell = row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.notes == (
        "alerts not checked: code scanning off or not accessible (HTTP 404)",
    )


def test_turn_me_when_author() -> None:
    """I authored the PR: my turn."""
    (row,) = _build(_data(health=OPEN, author="me"))
    assert row.cells.get(TURN_CELL) == TURN_ME


def test_turn_me_when_requested_reviewer() -> None:
    """I am a requested reviewer (compared casefolded): my turn."""
    (row,) = _build(_data(health=OPEN, requested_reviewers=("bob", "ME")))
    assert row.cells.get(TURN_CELL) == TURN_ME


def test_turn_others_when_waiting_for_author() -> None:
    """An approved PR of another author waits for them: others' turn."""
    data = _data(health=APPROVED)
    assert pr_next_action(data, "me")[0] == WAITING_RANK
    (row,) = _build(data)
    assert row.cells.get(TURN_CELL) == TURN_OTHERS


def test_no_turn_for_review_of_other_author() -> None:
    """Not approved, another author, me not requested: no Turn cell."""
    data = _data(health=OPEN, requested_reviewers=("bob",))
    assert pr_next_action(data, "me")[0] == 3
    (row,) = _build(data)
    assert TURN_CELL.name not in row.cells.values


@pytest.mark.parametrize(
    ("rank", "expected"),
    [(0, ""), (1, ""), (2, ""), (3, ""), (WAITING_RANK, TURN_OTHERS)],
)
def test_pr_turn_by_rank(rank: int, expected: str) -> None:
    """Another author and me not requested: only the waiting rank gives a turn."""
    data = _data(requested_reviewers=("bob",))
    assert pr_turn(data, rank, "me") == expected


@pytest.mark.parametrize("rank", [0, 1, 2, 3, WAITING_RANK])
def test_pr_turn_me_beats_rank(rank: int) -> None:
    """Author or requested reviewer me gives my turn at every rank."""
    assert pr_turn(_data(author="Me"), rank, "me") == TURN_ME
    assert pr_turn(_data(requested_reviewers=("me",)), rank, "ME") == TURN_ME


def test_pr_turn_unknown_me() -> None:
    """Without a known current user nothing is mine."""
    assert pr_turn(_data(author="me", requested_reviewers=("me",)), 3, None) == ""
