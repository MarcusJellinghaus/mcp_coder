"""Tests for hub.core.assess.pr_cell: what the PR cell takes from ``RowMemory``.

The remembered PR number of merged and kept rows, and the tooltip-only notes
(``health_notes``, ``pr_unchanged_since``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime

from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.pr_cell import (
    PrCell,
    PrCellContributor,
    PrFlag,
    health_notes,
    merge_ready,
)
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import RowView
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.core.assess.pr_cell_rows import (
    CTX,
    GREEN,
    NO_PR,
    S01,
    S10,
    S99,
    S99F,
    kept_row,
    pr_cell_of,
    pr_facts,
    pr_row,
)

MERGED_LABEL_FLAG = PrFlag("merged", "label status-99:merged")
URL_42 = "https://github.com/owner/repo/pull/42"


def test_kept_row_with_merged_label_gets_remembered_number() -> None:
    cell = pr_cell_of(kept_row(None, (S99,), 42))
    assert cell == PrCell(number=42, url=URL_42, flags=(MERGED_LABEL_FLAG,))


def test_kept_row_without_merged_label_gets_merged_flag_from_memory() -> None:
    cell = pr_cell_of(kept_row(None, (S01,), 42))
    assert cell == PrCell(
        number=42,
        url=URL_42,
        flags=(PrFlag("merged", "issue closed while PR #42 was open"),),
    )


def test_kept_row_with_merged_label_and_no_remembered_number() -> None:
    assert pr_cell_of(kept_row(None, (S99,), None)) == PrCell(
        flags=(MERGED_LABEL_FLAG,)
    )


def test_kept_row_without_merged_label_or_number_gets_no_cell() -> None:
    assert pr_cell_of(kept_row(None, (S10,), None)) is None


def test_kept_row_ignores_leftover_open_pr_fact() -> None:
    assert merge_ready(GREEN, held=False) is True
    cell = pr_cell_of(kept_row(GREEN, (S10,), 42))
    assert cell is not None
    assert cell.merge_ready is False
    assert cell.number == 42
    assert cell.url == URL_42


def test_open_merged_row_without_open_pr_gets_remembered_number() -> None:
    cell = pr_cell_of(pr_row(NO_PR, (S99,), remembered=42))
    assert cell == PrCell(
        number=42, url=URL_42, branch="1-feature", flags=(MERGED_LABEL_FLAG,)
    )


def test_open_merged_row_with_ci_failing_keeps_the_flag() -> None:
    health = replace(NO_PR, ci_conclusion="failure")
    cell = pr_cell_of(pr_row(health, (S99,), remembered=42))
    assert cell is not None
    assert cell.number == 42
    assert cell.flags == (
        MERGED_LABEL_FLAG,
        PrFlag("CI failing", "CI runs on the head: failure"),
    )


def test_open_merged_row_without_pr_fact_gets_remembered_number() -> None:
    cell = pr_cell_of(pr_row(None, (S99,), remembered=42))
    assert cell == PrCell(number=42, url=URL_42, flags=(MERGED_LABEL_FLAG,))


def test_open_row_not_merged_gets_no_remembered_number() -> None:
    health = replace(NO_PR, ci_conclusion="failure")
    cell = pr_cell_of(pr_row(health, (S01,), remembered=42))
    assert cell is not None
    assert cell.number is None
    assert cell.url is None


def test_merge_failed_row_gets_no_remembered_number() -> None:
    cell = pr_cell_of(pr_row(None, (S99F,), remembered=42))
    assert cell == PrCell(
        flags=(PrFlag("merge failed", "label status-99f:merge-failed"),)
    )


def test_open_pr_number_wins_over_remembered_number() -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, pr_number=7), remembered=42))
    assert cell is not None
    assert cell.number == 7
    assert cell.url == "https://github.com/owner/repo/pull/7"


SINCE = datetime(2026, 3, 4, 5, 6, tzinfo=UTC)
ALERTS_NOTE = "alerts not checked: code scanning off or not accessible (HTTP 403)"
RUN_URL = "https://github.com/owner/repo/actions/runs/9"


def _since_note(since: datetime) -> str:
    return f"unchanged since {since.astimezone():%Y-%m-%d %H:%M}"


def test_health_notes_alerts_skipped() -> None:
    health = replace(GREEN, alerts_skipped=403)
    assert health_notes(health, None) == (ALERTS_NOTE,)


def test_health_notes_nothing() -> None:
    assert health_notes(GREEN, None) == ()


def test_health_notes_since() -> None:
    assert health_notes(GREEN, SINCE) == (_since_note(SINCE),)


def _row_with_since(health: PrHealth | None, labels: Sequence[str]) -> RowView:
    facts = pr_facts(health, labels)
    ctx = replace(
        CTX,
        memory={facts.key: RowMemory(last_pr_number=518, pr_unchanged_since=SINCE)},
    )
    return assess_row(
        facts,
        ctx,
        [StatusContributor(), PrCellContributor()],
        selected_by=("active",),
        stale=frozenset(),
    )


def test_open_pr_cell_has_ci_run_url_and_notes() -> None:
    health = replace(GREEN, ci_run_url=RUN_URL, alerts_skipped=403)
    cell = pr_cell_of(_row_with_since(health, (S10,)))
    assert cell is not None
    assert cell.ci_run_url == RUN_URL
    assert cell.notes == (ALERTS_NOTE, _since_note(SINCE))


def test_branch_only_cell_has_ci_run_url_and_no_since_note() -> None:
    """``pr_unchanged_since`` left over from an earlier PR gives no age line."""
    health = replace(NO_PR, ci_conclusion="failure", ci_run_url=RUN_URL)
    cell = pr_cell_of(_row_with_since(health, (S10,)))
    assert cell is not None
    assert cell.ci_run_url == RUN_URL
    assert cell.notes == ()


def test_label_only_cell_has_no_ci_run_url_or_notes() -> None:
    cell = pr_cell_of(_row_with_since(None, (S99,)))
    assert cell is not None
    assert cell.ci_run_url is None
    assert cell.notes == ()
