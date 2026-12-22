"""Tests for hub.core.assess.jenkins_mismatch: ``JenkinsMismatchContributor``."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.jenkins_mismatch import (
    LAUNCH_BOT_OFF,
    MISMATCH,
    JenkinsMismatchContributor,
    mismatch_facts,
    waiting_on_job,
)
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import Attention, CellMap, Fact, PartKey, RowFacts
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.jenkins import (
    BUILD_LIST,
    EXECUTORS,
    JENKINS,
    BuildList,
    JenkinsExecutors,
    JenkinsPart,
)
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from tests.hub.builders import (
    NOW,
    make_context,
    make_issue,
    make_repo_ref,
    make_row_facts,
)

PLAN_READY = "status-05:plan-ready"
IMPLEMENTING = "status-06:implementing"
CODE_REVIEW = "status-07:code-review"
JOB = "A/Executor"
REPO = dataclasses.replace(make_repo_ref("repo"), executor_job_path=JOB)
REGISTRY = RepoRegistry(refs=(REPO,))
KEY = (REPO.full_name, 1)

SUMMARY = ExecutorSummary(busy=1, total=2, queued=0)
EXECUTORS_OK: dict[PartKey[Any], Fact[Any]] = {
    EXECUTORS: Fact(JenkinsExecutors(SUMMARY, None), NOW)
}
LAUNCH_BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})


def _ago(minutes: int) -> datetime:
    return NOW - timedelta(minutes=minutes)


def _build(
    number: int,
    *,
    step: str = "implement",
    status: str = "success",
    started: int = 30,
    duration_min: int | None = 20,
) -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=_ago(started),
        duration_ms=None if duration_min is None else duration_min * 60_000,
        url=f"https://jenkins/job/{JOB}/{number}/",
        display_name=f"repo - #1 - {step} - #{number}",
        label=f"repo - #1 - {step}",
    )


def _facts(
    label: str,
    *,
    part: JenkinsPart | None = None,
    repo_job: bool = True,
    fetched_at: datetime = NOW,
) -> RowFacts:
    parts = {JENKINS.name: Fact(part, NOW)} if part is not None else {}
    repo = REPO if repo_job else make_repo_ref("repo")
    facts = make_row_facts(make_issue(1, labels=[label]), repo=repo, parts=parts)
    return dataclasses.replace(facts, issue=Fact(facts.issue.value, fetched_at))


def _draft(
    facts: RowFacts,
    *,
    memory: RowMemory | None = None,
    global_facts: Mapping[PartKey[Any], Fact[Any]] | None = None,
    settings: Settings | None = None,
) -> RowDraft:
    ctx = make_context(
        labels=load_label_catalogue(),
        repos=RepoRegistry(refs=(facts.repo,)),
        memory={KEY: memory} if memory is not None else {},
        global_facts=EXECUTORS_OK if global_facts is None else global_facts,
        settings=settings or Settings({}),
    )
    draft = RowDraft()
    StatusContributor().contribute(facts, ctx, draft)
    JenkinsMismatchContributor().contribute(facts, ctx, draft)
    return draft


def _seen(label: str, minutes: int) -> RowMemory:
    return RowMemory(status_first_seen_at=(label, _ago(minutes)))


def _assert_nothing(draft: RowDraft) -> None:
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons
    assert not draft.why


def test_contributor_spec() -> None:
    contributor = JenkinsMismatchContributor()
    assert (contributor.name, contributor.order) == ("jenkins_mismatch", 200)


def test_m1_busy_label_without_build() -> None:
    draft = _draft(_facts(IMPLEMENTING), memory=_seen(IMPLEMENTING, 10))
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == ["no build running, label is stuck"]
    assert not draft.why


def test_m2_build_running_under_another_label() -> None:
    running = _build(412, status="running", started=20, duration_min=None)
    part = JenkinsPart(running, {}, frozenset(), running)
    draft = _draft(_facts(CODE_REVIEW, part=part), memory=_seen(CODE_REVIEW, 10))
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == [
        f"build #412 implement still running, label already {CODE_REVIEW}"
    ]


def test_m3_build_ended_label_unchanged() -> None:
    finished = _build(411, status="failure", started=25, duration_min=20)
    part = JenkinsPart(finished, {"implement": finished}, frozenset(), None)
    draft = _draft(_facts(IMPLEMENTING, part=part), memory=_seen(IMPLEMENTING, 30))
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == [
        f"build #411 ended failure, label still {IMPLEMENTING}"
    ]


def test_mismatch_reaches_row_view() -> None:
    facts = _facts(IMPLEMENTING)
    ctx = make_context(
        labels=load_label_catalogue(),
        repos=REGISTRY,
        memory={KEY: _seen(IMPLEMENTING, 10)},
        global_facts=EXECUTORS_OK,
    )
    row = assess_row(
        facts, ctx, CONTRIBUTORS, selected_by=("active",), stale=frozenset()
    )
    assert row.attention is Attention.DARK_RED
    assert "no build running, label is stuck" in row.attention_reasons


def test_busy_label_with_running_build_of_its_step_is_normal() -> None:
    running = _build(412, status="running", started=20, duration_min=None)
    part = JenkinsPart(running, {}, frozenset(), running)
    draft = _draft(_facts(IMPLEMENTING, part=part), memory=_seen(IMPLEMENTING, 10))
    _assert_nothing(draft)


def test_running_build_behind_newer_finished_build_is_not_m1() -> None:
    running = _build(412, status="running", started=40, duration_min=None)
    newer = _build(413, step="create-pr", status="success", started=10, duration_min=2)
    part = JenkinsPart(newer, {"create-pr": newer}, frozenset(), running)
    draft = _draft(_facts(IMPLEMENTING, part=part), memory=_seen(IMPLEMENTING, 10))
    _assert_nothing(draft)


def test_running_build_behind_newer_finished_build_fires_m2() -> None:
    running = _build(412, status="running", started=40, duration_min=None)
    newer = _build(413, step="create-pr", status="success", started=10, duration_min=2)
    part = JenkinsPart(newer, {"create-pr": newer}, frozenset(), running)
    draft = _draft(_facts(CODE_REVIEW, part=part), memory=_seen(CODE_REVIEW, 10))
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == [
        f"build #412 implement still running, label already {CODE_REVIEW}"
    ]


def test_pickup_without_builds_waits_with_launch_bot_off() -> None:
    draft = _draft(_facts(PLAN_READY), memory=_seen(PLAN_READY, 10))
    assert draft.attention is Attention.NONE
    assert not draft.attention_reasons
    assert draft.why == ["waiting: nothing running or queued", LAUNCH_BOT_OFF]


def test_pickup_with_launch_bot_on_has_no_launch_line() -> None:
    draft = _draft(
        _facts(PLAN_READY), memory=_seen(PLAN_READY, 10), settings=LAUNCH_BOT_ON
    )
    assert draft.attention is Attention.NONE
    assert draft.why == ["waiting: nothing running or queued"]


def test_pickup_waits_with_executors_busy_at_capacity() -> None:
    at_capacity: dict[PartKey[Any], Fact[Any]] = {
        EXECUTORS: Fact(
            JenkinsExecutors(
                ExecutorSummary(busy=5, total=7, queued=0), None, capacity=5
            ),
            NOW,
        )
    }
    draft = _draft(
        _facts(PLAN_READY),
        memory=_seen(PLAN_READY, 10),
        global_facts=at_capacity,
        settings=LAUNCH_BOT_ON,
    )
    assert draft.why == ["waiting: executors busy 5/5"]


def test_pickup_with_queued_build_does_not_wait() -> None:
    part = JenkinsPart(None, {}, frozenset({"implement"}), None)
    _assert_nothing(_draft(_facts(PLAN_READY, part=part)))


def test_no_executors_fact_does_nothing() -> None:
    draft = _draft(
        _facts(IMPLEMENTING), memory=_seen(IMPLEMENTING, 10), global_facts={}
    )
    _assert_nothing(draft)


def test_executors_fact_with_error_does_nothing() -> None:
    failed: dict[PartKey[Any], Fact[Any]] = {
        EXECUTORS: Fact(JenkinsExecutors(SUMMARY, None), NOW, error="boom")
    }
    draft = _draft(
        _facts(IMPLEMENTING), memory=_seen(IMPLEMENTING, 10), global_facts=failed
    )
    _assert_nothing(draft)


def test_not_configured_does_nothing() -> None:
    not_configured: dict[PartKey[Any], Fact[Any]] = {EXECUTORS: Fact(None, NOW)}
    draft = _draft(
        _facts(PLAN_READY), memory=_seen(PLAN_READY, 10), global_facts=not_configured
    )
    _assert_nothing(draft)


def test_repo_without_executor_job_path_does_nothing() -> None:
    draft = _draft(_facts(IMPLEMENTING, repo_job=False), memory=_seen(IMPLEMENTING, 10))
    _assert_nothing(draft)


def test_no_resolved_status_does_nothing() -> None:
    draft = _draft(_facts("status-99:unknown"), memory=_seen(IMPLEMENTING, 10))
    assert draft.status is None
    assert draft.attention_reasons == ["unknown status label status-99:unknown"]
    assert not draft.why


def test_first_seen_of_another_status_starts_grace_now() -> None:
    facts = _facts(IMPLEMENTING)
    ctx = make_context(
        labels=load_label_catalogue(),
        repos=REGISTRY,
        memory={KEY: _seen(PLAN_READY, 10)},
        global_facts=EXECUTORS_OK,
    )
    inputs = mismatch_facts(facts, ctx, IMPLEMENTING, "bot_busy")
    assert inputs is not None
    assert inputs.status_first_seen_at == NOW
    _assert_nothing(_draft(facts, memory=_seen(PLAN_READY, 10)))


def test_refreshed_at_after_build_end_counts_as_read() -> None:
    finished = _build(411, status="failure", started=25, duration_min=20)
    part = JenkinsPart(finished, {"implement": finished}, frozenset(), None)
    facts = _facts(IMPLEMENTING, part=part, fetched_at=_ago(20))
    seen = _seen(IMPLEMENTING, 30)

    _assert_nothing(_draft(facts, memory=seen))

    refreshed = dataclasses.replace(seen, refreshed_at=_ago(1))
    draft = _draft(facts, memory=refreshed)
    assert draft.attention is Attention.DARK_RED
    assert draft.attention_reasons == [
        f"build #411 ended failure, label still {IMPLEMENTING}"
    ]


def test_mismatch_facts_of_running_and_finished_builds() -> None:
    running = _build(413, status="running", started=2, duration_min=None)
    finished = _build(411, status="failure", started=25, duration_min=20)
    part = JenkinsPart(
        running, {"implement": finished}, frozenset({"create-pr"}), running
    )
    ctx = make_context(
        repos=REGISTRY,
        global_facts=EXECUTORS_OK,
    )
    inputs = mismatch_facts(_facts(IMPLEMENTING, part=part), ctx, IMPLEMENTING, None)
    assert inputs is not None
    assert inputs.step == "implement"
    assert inputs.dispatch_label == PLAN_READY
    assert inputs.busy_label == IMPLEMENTING
    assert inputs.running is not None
    assert inputs.running.number == 413
    assert inputs.running.busy_label == IMPLEMENTING
    assert inputs.running.end is None
    assert inputs.running.waiting is False
    assert inputs.finished["implement"].end == _ago(5)
    assert inputs.queued_steps == frozenset({"create-pr"})
    assert inputs.executors == SUMMARY
    assert inputs.issue_read_at == NOW


def test_unparsable_running_build_is_skipped() -> None:
    running = dataclasses.replace(
        _build(413, status="running", duration_min=None),
        label=None,
        display_name="#413",
    )
    ctx = make_context(
        repos=REGISTRY,
        global_facts=EXECUTORS_OK,
    )
    part = JenkinsPart(running, {}, frozenset(), running)
    inputs = mismatch_facts(_facts(IMPLEMENTING, part=part), ctx, IMPLEMENTING, None)
    assert inputs is not None
    assert inputs.running is None


def test_m1_sets_mismatch_cell_with_attention_reason() -> None:
    draft = _draft(_facts(IMPLEMENTING), memory=_seen(IMPLEMENTING, 10))
    cell = CellMap(draft.cells).get(MISMATCH)
    assert cell is not None
    assert cell.kind == "M1"
    assert [cell.reason] == draft.attention_reasons


def test_waiting_sets_mismatch_cell_with_first_why_line() -> None:
    draft = _draft(_facts(PLAN_READY), memory=_seen(PLAN_READY, 10))
    cell = CellMap(draft.cells).get(MISMATCH)
    assert cell is not None
    assert cell.kind == "waiting"
    assert cell.reason == draft.why[0]


def _unnamed(number: int, job_path: str = JOB) -> BuildInfo:
    return dataclasses.replace(
        _build(number, status="running", started=5, duration_min=None),
        job_path=job_path,
        display_name=f"#{number}",
        label=None,
    )


def _with_build_list(*builds: BuildInfo) -> dict[PartKey[Any], Fact[Any]]:
    paths = tuple(dict.fromkeys(b.job_path for b in builds))
    return {**EXECUTORS_OK, BUILD_LIST: Fact(BuildList(paths, builds), NOW)}


def test_waiting_build_on_executor_job_silences_m1() -> None:
    draft = _draft(
        _facts(IMPLEMENTING),
        memory=_seen(IMPLEMENTING, 10),
        global_facts=_with_build_list(_unnamed(9)),
    )
    _assert_nothing(draft)
    assert CellMap(draft.cells).get(MISMATCH) is None


def test_waiting_build_on_another_job_does_not_silence_m1() -> None:
    draft = _draft(
        _facts(IMPLEMENTING),
        memory=_seen(IMPLEMENTING, 10),
        global_facts=_with_build_list(_unnamed(9, "B/Executor")),
    )
    assert draft.attention_reasons == ["no build running, label is stuck"]


def test_named_running_build_of_another_issue_does_not_silence_m1() -> None:
    other = dataclasses.replace(
        _build(9, status="running", started=5, duration_min=None),
        display_name="repo - #2 - implement - #9",
        label="repo - #2 - implement",
    )
    draft = _draft(
        _facts(IMPLEMENTING),
        memory=_seen(IMPLEMENTING, 10),
        global_facts=_with_build_list(other),
    )
    assert draft.attention_reasons == ["no build running, label is stuck"]


def test_failed_build_list_does_not_silence_m1() -> None:
    failed: dict[PartKey[Any], Fact[Any]] = {
        **EXECUTORS_OK,
        BUILD_LIST: Fact(BuildList((JOB,), (_unnamed(9),)), NOW, error="boom"),
    }
    draft = _draft(
        _facts(IMPLEMENTING), memory=_seen(IMPLEMENTING, 10), global_facts=failed
    )
    assert draft.attention_reasons == ["no build running, label is stuck"]


def test_waiting_build_on_executor_job_silences_pickup_wait() -> None:
    draft = _draft(
        _facts(PLAN_READY),
        memory=_seen(PLAN_READY, 10),
        global_facts=_with_build_list(_unnamed(9)),
    )
    _assert_nothing(draft)


def test_waiting_build_leaves_m3_unchanged() -> None:
    finished = _build(411, status="failure", started=25, duration_min=20)
    part = JenkinsPart(finished, {"implement": finished}, frozenset(), None)
    draft = _draft(
        _facts(IMPLEMENTING, part=part),
        memory=_seen(IMPLEMENTING, 30),
        global_facts=_with_build_list(_unnamed(9)),
    )
    assert draft.attention_reasons == [
        f"build #411 ended failure, label still {IMPLEMENTING}"
    ]


def test_waiting_on_job() -> None:
    facts = _with_build_list(_unnamed(9))
    assert waiting_on_job(facts, JOB) is True
    assert waiting_on_job(facts, "B/Executor") is False
    assert waiting_on_job(facts, None) is False
    assert waiting_on_job(facts, "") is False
    assert waiting_on_job(EXECUTORS_OK, JOB) is False


def test_waiting_on_job_ignores_named_and_finished_builds() -> None:
    named = _build(9, status="running", started=5, duration_min=None)
    finished = dataclasses.replace(_unnamed(10), status="success")
    assert waiting_on_job(_with_build_list(named, finished), JOB) is False


def test_waiting_on_job_with_failed_build_list() -> None:
    failed: dict[PartKey[Any], Fact[Any]] = {
        BUILD_LIST: Fact(BuildList((JOB,), (_unnamed(9),)), NOW, error="boom"),
    }
    assert waiting_on_job(failed, JOB) is False


def test_no_rule_fired_sets_no_mismatch_cell() -> None:
    running = _build(412, status="running", started=20, duration_min=None)
    part = JenkinsPart(running, {}, frozenset(), running)
    draft = _draft(_facts(IMPLEMENTING, part=part), memory=_seen(IMPLEMENTING, 10))
    assert CellMap(draft.cells).get(MISMATCH) is None
