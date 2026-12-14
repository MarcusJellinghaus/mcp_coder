"""Tests for services.issue_timeline.build_phases with a faked Jenkins client and log cache."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.jenkins_operations.phase_timeline import PHASE_LOGGER
from mcp_coder.services.issue_timeline import build_phases
from mcp_coder.services.issue_timeline.build_llm import LlmPart, LlmStep, ToolCall
from mcp_coder.services.issue_timeline.build_phases import (
    COLUMNS,
    LOCAL_ZONE_NOTE,
    MIN_GAP_S,
    NO_PHASES_NOTICE,
    OUTSIDE_PHASES,
    OUTSIDE_PHASES_AND_LLM,
    PIPELINE,
    RUNNING_NOTICE,
    BuildPhases,
    PhaseTimelineRow,
    build_phases_text,
    header_lines,
    load_build_phases,
    row_cells,
)
from mcp_coder.services.issue_timeline.render import format_duration

JOB = "A/Executor"
NUMBER = 42
B0 = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
NOW = B0 + timedelta(hours=1)
JSONL_1 = "repo/logs/mcp_coder_20261208_100100.jsonl"
JSONL_2 = "repo/logs/mcp_coder_20261208_100500.jsonl"
_LOGGER = f"{PHASE_LOGGER} - INFO - "


def _build(status: str = "success", duration_ms: int | None = 600_000) -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=NUMBER,
        status=status,
        timestamp=B0,
        duration_ms=duration_ms,
        url=f"https://jenkins/job/A/job/Executor/{NUMBER}/",
        display_name="repo - #1 - implement - #42",
    )


def _at(minutes: float) -> datetime:
    return B0 + timedelta(minutes=minutes)


def _record(minutes: float, message: str) -> str:
    return json.dumps(
        {
            "name": PHASE_LOGGER,
            "message": message,
            "timestamp": _at(minutes).isoformat(),
        }
    )


def _jsonl(*lines: str) -> bytes:
    return "\n".join(lines).encode("utf-8")


FILE_1 = _jsonl(
    _record(1, "phase=implement event=start workflow=implement step=2"),
    '{"name": "mcp_coder.other", "message": "not a phase"}',
    _record(2, "phase=ci_wait event=start workflow=implement"),
    _record(3, "phase=ci_wait event=end status=ok duration_s=60 workflow=implement"),
    _record(
        5,
        "phase=implement event=end status=ok duration_s=240 workflow=implement step=2",
    ),
)
FILE_2 = _jsonl(
    _record(5.5, "phase=ci_wait event=start workflow=implement"),
    _record(6, "phase=ci_wait event=end status=error duration_s=30 workflow=implement"),
    _record(6 + 10 / 60, "phase=push event=start workflow=implement"),
    _record(7, "phase=push event=end status=ok duration_s=50 workflow=implement"),
)


class FakeClient:
    """Scripted Jenkins client; records every request."""

    def __init__(self) -> None:
        self.build = _build()
        self.build_error: Exception | None = None
        self.artifacts: list[str] = []
        self.artifacts_error: Exception | None = None
        self.files: dict[str, bytes] = {}
        self.console = ""
        self.requests: list[tuple[str, object]] = []

    def get_build(self, job_path: str, build_number: int) -> BuildInfo:
        """Record the request; raise ``build_error`` or return ``build``."""
        self.requests.append(("build", (job_path, build_number)))
        if self.build_error is not None:
            raise self.build_error
        return self.build

    def get_build_artifacts(self, job_path: str, build_number: int) -> list[str]:
        """Record the request; raise ``artifacts_error`` or return the paths."""
        self.requests.append(("artifacts", (job_path, build_number)))
        if self.artifacts_error is not None:
            raise self.artifacts_error
        return list(self.artifacts)

    def download_artifact(
        self, job_path: str, build_number: int, relative_path: str
    ) -> bytes:
        """Record the request; return the scripted file."""
        self.requests.append(("download", relative_path))
        return self.files[relative_path]

    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Record the request; return the scripted console."""
        self.requests.append(("console", (job_path, build_number)))
        return self.console


class FakeLogCache:
    """Stands in for ``LogCache``: records ``finished`` and always fetches."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, bool]] = []

    def get(
        self,
        job_path: str,
        number: int,
        finished: bool,
        fetch: Callable[[str, int], str],
    ) -> str:
        """Record the call and return ``fetch(job_path, number)``."""
        self.calls.append((job_path, number, finished))
        return fetch(job_path, number)


class Fakes:
    """The installed Jenkins client and log cache fakes."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.client = FakeClient()
        self.cache = FakeLogCache()
        monkeypatch.setattr(build_phases, "create_jenkins_client", lambda: self.client)
        monkeypatch.setattr(build_phases, "open_log_cache", lambda: self.cache)


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    return Fakes(monkeypatch)


NOT_CONFIGURED = LlmPart((), "LLM not configured", None)


class FakeLlm:
    """Stands in for ``load_llm_part``: records the call, returns ``part``."""

    def __init__(self) -> None:
        self.part = NOT_CONFIGURED
        self.calls: list[tuple[str, int, float]] = []

    def load(self, job_path: str, number: int, build_end: float) -> LlmPart:
        """Record the call and return ``part``."""
        self.calls.append((job_path, number, build_end))
        return self.part


@pytest.fixture(name="llm", autouse=True)
def fixture_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLlm:
    """Keep every test away from the real MLflow config."""
    fake = FakeLlm()
    monkeypatch.setattr(build_phases, "load_llm_part", fake.load)
    return fake


def _load() -> BuildPhases:
    return load_build_phases(JOB, NUMBER, NOW)


def _kinds(
    phases: BuildPhases,
) -> list[tuple[str, str, datetime | None, datetime | None]]:
    return [(r.kind, r.name, r.start, r.end) for r in phases.rows]


def _times(row: PhaseTimelineRow) -> tuple[datetime, datetime]:
    assert row.start is not None and row.end is not None
    return row.start, row.end


def _console_line(clock: str, text: str, prefix: str | None = None) -> str:
    stamp = f"[{prefix}] " if prefix else ""
    return f"{stamp}2026-12-08 {clock} - {_LOGGER}{text}"


def test_jsonl_logs_each_paired_and_combined(fakes: Fakes) -> None:
    fakes.client.artifacts = ["result.txt", JSONL_1, JSONL_2]
    fakes.client.files = {JSONL_1: FILE_1, JSONL_2: FILE_2}

    phases = _load()

    assert phases.build == fakes.client.build
    assert phases.now == NOW
    assert phases.source == "2 mcp_coder log file(s)"
    assert phases.phases_error is None
    assert phases.notes == ()
    assert ("download", JSONL_1) in fakes.client.requests
    assert ("download", JSONL_2) in fakes.client.requests
    assert not any(kind == "console" for kind, _ in fakes.client.requests)
    assert not fakes.cache.calls
    assert _kinds(phases) == [
        ("pipeline", PIPELINE, _at(0), _at(1)),
        ("phase", "implement", _at(1), _at(5)),
        ("phase", "ci_wait", _at(2), _at(3)),
        ("outside", OUTSIDE_PHASES, _at(5), _at(5.5)),
        ("phase", "ci_wait", _at(5.5), _at(6)),
        ("phase", "push", _at(6 + 10 / 60), _at(7)),
        ("pipeline", PIPELINE, _at(7), _at(10)),
    ]
    assert phases.outside_total == timedelta(seconds=40)
    assert all(t.tzinfo == UTC for r in phases.rows for t in _times(r))


def test_gap_rows_from_min_gap_only(fakes: Fakes) -> None:
    fakes.client.artifacts = [JSONL_1, JSONL_2]
    fakes.client.files = {JSONL_1: FILE_1, JSONL_2: FILE_2}

    phases = _load()

    outside = [r for r in phases.rows if r.kind == "outside"]
    assert MIN_GAP_S == 20.0
    assert [(end - start).total_seconds() for start, end in map(_times, outside)] == [
        30.0
    ]
    assert all(r.status is None and r.self_time is None for r in outside)


def test_nested_phase_depth_and_self_time(fakes: Fakes) -> None:
    fakes.client.artifacts = [JSONL_1]
    fakes.client.files = {JSONL_1: FILE_1}

    phases = _load()

    by_name = {r.name: r for r in phases.rows if r.kind == "phase"}
    implement, ci_wait = by_name["implement"], by_name["ci_wait"]
    assert (implement.depth, implement.status, implement.step) == (0, "ok", "2")
    assert implement.self_time == timedelta(minutes=3)
    assert (ci_wait.depth, ci_wait.status, ci_wait.step) == (1, "ok", None)
    assert ci_wait.self_time == timedelta(minutes=1)
    assert phases.source == "1 mcp_coder log file(s)"


@pytest.mark.parametrize(
    ("status", "duration_ms", "finished"),
    [("success", 600_000, True), ("running", None, False), ("unknown", None, False)],
    ids=["finished", "running", "unknown"],
)
def test_console_through_cache(
    fakes: Fakes, status: str, duration_ms: int | None, finished: bool
) -> None:
    fakes.client.build = _build(status, duration_ms)
    fakes.client.console = "\n".join(
        [
            "Started by user AutoRunner",
            _console_line(
                "11:01:00,000",
                "phase=implement event=start workflow=implement",
                "2026-12-08T10:01:00.000Z",
            ),
            _console_line("11:02:00,000", "phase=push event=start workflow=implement"),
            _console_line(
                "11:03:00,000",
                "phase=push event=end status=ok duration_s=60 workflow=implement",
            ),
        ]
    )

    phases = _load()

    assert fakes.cache.calls == [(JOB, NUMBER, finished)]
    assert ("console", (JOB, NUMBER)) in fakes.client.requests
    assert phases.source == "console"
    assert phases.phases_error is None
    assert phases.notes == ()
    by_name = {r.name: r for r in phases.rows if r.kind == "phase"}
    assert by_name["implement"].start == _at(1)
    assert by_name["implement"].status == "unfinished"
    assert by_name["implement"].end == _at(3)
    assert (by_name["push"].start, by_name["push"].end) == (_at(2), _at(3))
    end = _at(10) if finished else NOW
    assert phases.rows[-1] == PhaseTimelineRow("pipeline", PIPELINE, _at(3), end)


def test_console_without_timestamper_uses_local_zone(fakes: Fakes) -> None:
    fakes.client.console = "\n".join(
        [
            _console_line("11:01:00,000", "phase=push event=start workflow=implement"),
            _console_line(
                "11:02:00,000",
                "phase=push event=end status=ok duration_s=60 workflow=implement",
            ),
        ]
    )

    phases = _load()

    assert phases.notes == (LOCAL_ZONE_NOTE,)
    (push,) = [r for r in phases.rows if r.kind == "phase"]
    start, end = _times(push)
    assert start == datetime(2026, 12, 8, 11, 1, 0).astimezone(UTC)
    assert end == datetime(2026, 12, 8, 11, 2, 0).astimezone(UTC)
    assert start.tzinfo == UTC


@pytest.mark.parametrize(
    ("status", "duration_ms", "notice"),
    [("running", None, RUNNING_NOTICE), ("success", 600_000, NO_PHASES_NOTICE)],
    ids=["running", "finished"],
)
def test_no_phase_lines_notice(
    fakes: Fakes, status: str, duration_ms: int | None, notice: str
) -> None:
    fakes.client.build = _build(status, duration_ms)
    fakes.client.console = "Started by user AutoRunner\nno phase lines here"

    phases = _load()

    assert phases.notes == (notice,)
    assert phases.rows == ()
    assert phases.outside_total == timedelta(0)
    assert phases.source == "console"
    assert phases.phases_error is None


def test_malformed_phase_line(fakes: Fakes) -> None:
    fakes.client.console = _console_line(
        "11:01:00,000", "phase=push event=end duration_s=60 workflow=implement"
    )

    phases = _load()

    assert phases.phases_error is not None
    assert phases.phases_error.startswith("malformed phase line: ")
    assert "status" in phases.phases_error
    assert phases.rows == ()
    assert phases.source is None


def test_artifact_list_error_is_phases_error(fakes: Fakes) -> None:
    fakes.client.artifacts_error = JenkinsError("boom")

    phases = _load()

    assert phases == BuildPhases(
        build=fakes.client.build,
        now=NOW,
        rows=(),
        source=None,
        outside_total=timedelta(0),
        notes=(),
        phases_error="Jenkins: boom",
        llm_error="LLM not configured",
    )


def test_get_build_error_raises(fakes: Fakes) -> None:
    fakes.client.build_error = JenkinsError("no such build")

    with pytest.raises(JenkinsError, match="no such build"):
        _load()

    assert [kind for kind, _ in fakes.client.requests] == ["build"]


LOCAL_START = datetime(2026, 12, 8, 11, 0, 0).astimezone(UTC)
ROW = PhaseTimelineRow(
    kind="phase",
    name="implement",
    start=LOCAL_START,
    end=LOCAL_START + timedelta(seconds=90),
    depth=1,
    status="ok",
    step="2",
    self_time=timedelta(seconds=30),
)


def test_row_cells_one_per_column() -> None:
    cells = row_cells(ROW)

    assert COLUMNS == ("Start", "End", "Duration", "What", "Status", "Self-time")
    assert cells == (
        "11:00:00",
        "11:01:30",
        "1 min",
        "  implement step=2",
        "ok",
        "30 s",
    )


def test_row_cells_gap_row() -> None:
    row = PhaseTimelineRow(
        "outside", OUTSIDE_PHASES, LOCAL_START, LOCAL_START + timedelta(seconds=25)
    )

    assert row_cells(row) == (
        "11:00:00",
        "11:00:25",
        "25 s",
        OUTSIDE_PHASES,
        "",
        "",
    )


def test_build_phases_text() -> None:
    phases = BuildPhases(
        build=_build(),
        now=NOW,
        rows=(ROW,),
        source="console",
        outside_total=timedelta(seconds=40),
        notes=(LOCAL_ZONE_NOTE,),
        phases_error=None,
    )

    assert build_phases_text(phases) == "\n".join(
        [
            "repo - #1 - implement - #42  success",
            "source: console",
            LOCAL_ZONE_NOTE,
            "outside phases: 40 s",
            "11:00:00  |  11:01:30  |  1 min  |    implement step=2  |  ok  |  30 s",
        ]
    )


def test_header_lines_error_without_display_name() -> None:
    build = BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=NUMBER,
        status="failure",
        timestamp=B0,
        duration_ms=1000,
        url="u",
    )
    phases = BuildPhases(build, NOW, (), None, timedelta(0), (), "Jenkins: boom")

    assert header_lines(phases) == ["#42  failure", "Jenkins: boom"]


STORE = "C:/mlflow/mlflow.db"


def _sec(seconds: int) -> datetime:
    return B0 + timedelta(seconds=seconds)


REVIEW = LlmStep(
    "review",
    "implement",
    _sec(135),
    _sec(165),
    "ok",
    (ToolCall("read_file", _sec(150), timedelta(seconds=5)),),
)
FIX = LlmStep(
    "fix", "implement", _sec(210), _sec(240), "ok", (ToolCall("edit_file", None, None),)
)
SUMMARY = LlmStep("summary", None, _sec(303), _sec(306), "ok", ())
LOADED = LlmPart((REVIEW, FIX, SUMMARY), None, STORE)


def _rows_with_depth(
    phases: BuildPhases,
) -> list[tuple[str, str, datetime | None, datetime | None, int]]:
    return [(r.kind, r.name, r.start, r.end, r.depth) for r in phases.rows]


def _two_files(fakes: Fakes) -> None:
    fakes.client.artifacts = [JSONL_1, JSONL_2]
    fakes.client.files = {JSONL_1: FILE_1, JSONL_2: FILE_2}


def test_outside_phases_and_llm_label() -> None:
    assert OUTSIDE_PHASES_AND_LLM == "outside phases and LLM"


def test_llm_part_loaded_with_build_end(fakes: Fakes, llm: FakeLlm) -> None:
    _two_files(fakes)

    _load()

    assert llm.calls == [(JOB, NUMBER, _at(10).timestamp())]


def test_loaded_llm_rows_placed_in_phase_tree(fakes: Fakes, llm: FakeLlm) -> None:
    _two_files(fakes)
    llm.part = LOADED

    phases = _load()

    assert phases.llm_error is None
    assert phases.llm_store == STORE
    assert phases.llm_loaded
    assert _rows_with_depth(phases) == [
        ("pipeline", PIPELINE, _at(0), _at(1), 0),
        ("phase", "implement", _at(1), _at(5), 0),
        ("phase", "ci_wait", _at(2), _at(3), 1),
        ("llm", "LLM review workflow=implement", _sec(135), _sec(165), 2),
        ("tool", "read_file", _sec(150), _sec(155), 3),
        ("llm", "LLM fix workflow=implement", _sec(210), _sec(240), 1),
        ("tool", "edit_file", None, None, 2),
        ("llm", "LLM summary", _sec(303), _sec(306), 0),
        ("outside", OUTSIDE_PHASES_AND_LLM, _sec(306), _at(5.5), 0),
        ("phase", "ci_wait", _at(5.5), _at(6), 0),
        ("phase", "push", _at(6 + 10 / 60), _at(7), 0),
        ("pipeline", PIPELINE, _at(7), _at(10), 0),
    ]
    llm_rows = [r for r in phases.rows if r.kind in ("llm", "tool")]
    assert all(r.self_time is None and r.step is None for r in llm_rows)
    assert [r.status for r in llm_rows if r.kind == "llm"] == ["ok", "ok", "ok"]


def test_loaded_llm_time_leaves_self_time_and_outside(
    fakes: Fakes, llm: FakeLlm
) -> None:
    _two_files(fakes)
    llm.part = LOADED

    phases = _load()

    self_times = [(r.name, r.self_time) for r in phases.rows if r.kind == "phase"]
    assert self_times == [
        ("implement", timedelta(seconds=150)),
        ("ci_wait", timedelta(seconds=30)),
        ("ci_wait", timedelta(seconds=30)),
        ("push", timedelta(seconds=50)),
    ]
    assert phases.outside_total.total_seconds() == pytest.approx(37.0)
    lines = header_lines(phases)
    assert lines[-2:] == [
        f"LLM steps: 3 from {STORE}",
        f"{OUTSIDE_PHASES_AND_LLM}: {format_duration(phases.outside_total)}",
    ]


def test_greyed_llm_part_keeps_phase_view(fakes: Fakes, llm: FakeLlm) -> None:
    _two_files(fakes)
    llm.part = LlmPart((), "MLflow DB is locked", STORE)

    phases = _load()

    assert not phases.llm_loaded
    assert (phases.llm_error, phases.llm_store) == ("MLflow DB is locked", STORE)
    assert [r.kind for r in phases.rows] == [
        "pipeline",
        "phase",
        "phase",
        "outside",
        "phase",
        "phase",
        "pipeline",
    ]
    assert [r.name for r in phases.rows if r.kind == "outside"] == [OUTSIDE_PHASES]
    assert phases.outside_total == timedelta(seconds=40)
    implement = next(r for r in phases.rows if r.name == "implement")
    assert implement.self_time == timedelta(minutes=3)
    assert header_lines(phases)[-2:] == [
        "LLM steps: MLflow DB is locked",
        "outside phases: 40 s",
    ]


def test_phase_part_failed_llm_rows_top_level(fakes: Fakes, llm: FakeLlm) -> None:
    fakes.client.artifacts_error = JenkinsError("boom")
    llm.part = LOADED

    phases = _load()

    assert phases.phases_error == "Jenkins: boom"
    assert phases.llm_loaded
    assert [(r.kind, r.depth) for r in phases.rows] == [
        ("llm", 0),
        ("tool", 1),
        ("llm", 0),
        ("tool", 1),
        ("llm", 0),
    ]
    assert header_lines(phases)[-2:] == ["Jenkins: boom", f"LLM steps: 3 from {STORE}"]


def test_untimed_step_after_timed_rows(fakes: Fakes, llm: FakeLlm) -> None:
    _two_files(fakes)
    old = LlmStep("old", "implement", None, None, "ok", ())
    llm.part = LlmPart((old, REVIEW), None, STORE)

    phases = _load()

    last = phases.rows[-1]
    assert (last.kind, last.name, last.start, last.end, last.depth) == (
        "llm",
        "LLM old workflow=implement",
        None,
        None,
        0,
    )
    assert phases.rows[-2].kind == "pipeline"
    assert row_cells(last)[:3] == ("", "", "")


def test_row_cells_row_without_times() -> None:
    row = PhaseTimelineRow("tool", "edit_file", None, None, depth=2)

    assert row_cells(row) == ("", "", "", "    edit_file", "", "")
