"""Tests for hub.core.assess.jenkins_cell: ``JenkinsCellContributor``."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.jenkins_cell import (
    JENKINS_CELL,
    JenkinsCell,
    JenkinsCellContributor,
    newest_build_failed,
)
from mcp_coder.hub.core.memory import BuildExcerpt, RowMemory
from mcp_coder.hub.core.model import Attention, CellMap, Fact, PartKey, RowFacts
from mcp_coder.hub.core.sources.jenkins import EXECUTORS, JENKINS, JenkinsPart
from mcp_coder.hub.core.sources.log_growth import LogTail
from mcp_coder.jenkins_operations.console_log import LogExcerpt, LogMatch
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_row_facts,
)

KEY = (DEFAULT_REPO, 1)
JOB = "Windows-Agents/Executor"
EXCERPT = LogExcerpt((LogMatch("error", 7, "ValueError: boom"),), 1)


def _build(
    number: int,
    *,
    status: str = "success",
    label: str | None = "repo - #1 - implement",
    display_name: str | None = None,
    minutes_ago: int = 30,
) -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=NOW - timedelta(minutes=minutes_ago),
        duration_ms=None if status == "running" else 120_000,
        url=f"https://jenkins/job/{JOB}/{number}/",
        display_name=display_name if display_name is not None else f"#{number}",
        label=label,
    )


def _facts(
    newest: BuildInfo | None = None,
    *,
    part: bool = True,
    log_tail: LogTail | None = None,
) -> RowFacts:
    running = newest if newest is not None and newest.status == "running" else None
    parts = (
        {
            JENKINS.name: Fact(
                JenkinsPart(newest, {}, frozenset(), running, log_tail), NOW
            )
        }
        if part
        else {}
    )
    return make_row_facts(make_issue(1), parts=parts)


def _draft(
    facts: RowFacts,
    memory: RowMemory | None = None,
    global_facts: Mapping[PartKey[Any], Fact[Any]] | None = None,
) -> RowDraft:
    ctx = make_context(
        memory={KEY: memory} if memory is not None else {},
        global_facts=global_facts or {},
    )
    draft = RowDraft()
    JenkinsCellContributor().contribute(facts, ctx, draft)
    return draft


def _cell(
    facts: RowFacts,
    memory: RowMemory | None = None,
    global_facts: Mapping[PartKey[Any], Fact[Any]] | None = None,
) -> JenkinsCell | None:
    draft = _draft(facts, memory, global_facts)
    return CellMap(draft.cells).get(JENKINS_CELL)


def _running(number: int = 412) -> BuildInfo:
    return _build(
        number,
        status="running",
        display_name=f"repo - #1 - implement - #{number}",
        minutes_ago=120,
    )


def test_newest_build_of_part_wins_over_memory() -> None:
    cell = _cell(_facts(_build(412)), RowMemory(last_build=_build(400)))
    assert cell == JenkinsCell(
        number=412,
        status="success",
        url=f"https://jenkins/job/{JOB}/412/",
        waiting=False,
        running_minutes=None,
        step="implement",
        start=NOW - timedelta(minutes=30),
        duration_ms=120_000,
        label="repo - #1 - implement",
    )


def test_falls_back_to_last_build_without_part() -> None:
    cell = _cell(_facts(part=False), RowMemory(last_build=_build(400)))
    assert cell is not None
    assert cell.number == 400


def test_falls_back_to_last_build_when_part_has_no_build() -> None:
    cell = _cell(_facts(None), RowMemory(last_build=_build(400)))
    assert cell is not None
    assert cell.number == 400


def test_running_build_from_memory_is_not_shown_when_not_configured() -> None:
    not_configured: dict[PartKey[Any], Fact[Any]] = {EXECUTORS: Fact(None, NOW)}
    running = _build(400, status="running", minutes_ago=90)
    cell = _cell(_facts(part=False), RowMemory(last_build=running), not_configured)
    assert cell is None


def test_no_build_sets_no_cell() -> None:
    assert _cell(_facts(part=False)) is None
    assert _cell(_facts(None), RowMemory()) is None


def test_running_minutes_from_ctx_now() -> None:
    cell = _cell(
        _facts(
            _build(
                412,
                status="running",
                display_name="repo - #1 - implement - #412",
                minutes_ago=23,
            )
        )
    )
    assert cell is not None
    assert cell.running_minutes == 23
    assert cell.waiting is False


def test_unnamed_running_build_is_waiting() -> None:
    cell = _cell(_facts(_build(412, status="running", minutes_ago=1)))
    assert cell is not None
    assert cell.waiting is True


def test_finished_unnamed_build_is_not_waiting() -> None:
    cell = _cell(_facts(_build(412, status="failure")))
    assert cell is not None
    assert cell.waiting is False
    assert cell.running_minutes is None


def test_step_parsed_from_label() -> None:
    cell = _cell(_facts(_build(412, label="repo - #1 - create_plan")))
    assert cell is not None
    assert cell.step == "create_plan"
    assert cell.label == "repo - #1 - create_plan"


def test_label_falls_back_to_display_name() -> None:
    build = _build(412, label=None, display_name="repo - #1 - create_pr - #412")
    cell = _cell(_facts(build))
    assert cell is not None
    assert cell.step == "create_pr"
    assert cell.label == "repo - #1 - create_pr - #412"


def test_unparsable_label_has_no_step() -> None:
    cell = _cell(_facts(_build(412, label=None)))
    assert cell is not None
    assert cell.step is None
    assert cell.label == "#412"


def test_excerpt_of_shown_build_is_set() -> None:
    memory = RowMemory(build_excerpt=BuildExcerpt((JOB, 412), EXCERPT))
    cell = _cell(_facts(_build(412, status="failure")), memory)
    assert cell is not None
    assert cell.excerpt == EXCERPT


def test_excerpt_shown_for_last_build_from_memory() -> None:
    memory = RowMemory(
        last_build=_build(412, status="failure"),
        build_excerpt=BuildExcerpt((JOB, 412), EXCERPT),
    )
    cell = _cell(_facts(part=False), memory)
    assert cell is not None
    assert cell.number == 412
    assert cell.excerpt == EXCERPT


def test_excerpt_of_older_build_is_not_shown() -> None:
    memory = RowMemory(build_excerpt=BuildExcerpt((JOB, 412), EXCERPT))
    cell = _cell(_facts(_build(413, status="failure")), memory)
    assert cell is not None
    assert cell.excerpt is None


def test_excerpt_of_same_number_on_other_job_is_not_shown() -> None:
    memory = RowMemory(build_excerpt=BuildExcerpt(("Other/Job", 412), EXCERPT))
    cell = _cell(_facts(_build(412, status="failure")), memory)
    assert cell is not None
    assert cell.excerpt is None


def test_memory_without_excerpt_sets_none() -> None:
    cell = _cell(_facts(_build(412, status="failure")), RowMemory())
    assert cell is not None
    assert cell.excerpt is None


def test_quiet_tail_raises_dark_red() -> None:
    tail = LogTail(412, ("step 3", "waiting"), NOW - timedelta(minutes=75, seconds=30))
    draft = _draft(_facts(_running(), log_tail=tail))
    cell = CellMap(draft.cells).get(JENKINS_CELL)
    assert cell is not None
    assert cell.log_tail == tail
    assert draft.attention == Attention.DARK_RED
    assert draft.attention_reasons == ["no log output for 75 min (#412)"]


def test_tail_not_quiet_raises_no_attention() -> None:
    tail = LogTail(412, ("step 3",), None)
    draft = _draft(_facts(_running(), log_tail=tail))
    cell = CellMap(draft.cells).get(JENKINS_CELL)
    assert cell is not None
    assert cell.log_tail == tail
    assert draft.attention == Attention.NONE
    assert not draft.attention_reasons


def test_memory_fallback_has_no_tail() -> None:
    draft = _draft(_facts(part=False), RowMemory(last_build=_build(400)))
    cell = CellMap(draft.cells).get(JENKINS_CELL)
    assert cell is not None
    assert cell.log_tail is None
    assert draft.attention == Attention.NONE


def test_newest_build_failed_without_cell() -> None:
    assert newest_build_failed(None) is False


@pytest.mark.parametrize(
    ("status", "failed"),
    [
        ("success", False),
        ("running", False),
        ("failure", True),
        ("unstable", True),
        ("aborted", True),
    ],
)
def test_newest_build_failed_by_status(status: str, failed: bool) -> None:
    cell = _cell(_facts(_build(412, status=status)))
    assert cell is not None
    assert newest_build_failed(cell) is failed
