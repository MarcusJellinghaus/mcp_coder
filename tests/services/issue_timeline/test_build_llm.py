"""Tests for the LLM part of a build's timeline (``build_llm``)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.llm.mlflow_reader import BuildRuns, MlflowRun, StoreProblem
from mcp_coder.services.issue_timeline import build_llm
from mcp_coder.services.issue_timeline.build_llm import (
    NO_END_TIME,
    LlmPart,
    LlmStep,
    ToolCall,
    is_loaded,
    llm_intervals,
    load_llm_part,
    place,
)

STORE = "C:/mlflow/mlflow.db"
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def _iso(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).isoformat()


def _write_step(
    folder: Path,
    n: int,
    params: dict[str, Any],
    trace: list[Any] | None = None,
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"step_{n}_prompt.txt").write_text("prompt", encoding="utf-8")
    (folder / f"step_{n}_all_params.json").write_text(
        json.dumps(params), encoding="utf-8"
    )
    if trace is not None:
        (folder / f"step_{n}_tool_trace.json").write_text(
            json.dumps(trace), encoding="utf-8"
        )


def _run(folder: Path, end_ms: int | None = None, run_id: str = "r1") -> MlflowRun:
    return MlflowRun(run_id, int(T0.timestamp() * 1000), end_ms, folder)


def _patch_runs(monkeypatch: pytest.MonkeyPatch, *runs: MlflowRun) -> None:
    found = BuildRuns(store=STORE, runs=tuple(runs), problem=None)
    monkeypatch.setattr(build_llm, "find_build_runs", lambda job, number: found)


def _params(
    name: str | None = "implement",
    start: float | None = None,
    end: float | None = None,
    status: str | None = "finished",
    workflow: str = "implement",
) -> dict[str, Any]:
    params: dict[str, Any] = {"workflow": workflow, "status": status}
    if name is not None:
        params["step_name"] = name
    if start is not None:
        params["started_at"] = _iso(start)
    if end is not None:
        params["ended_at"] = _iso(end)
    return params


BUILD_END = (T0 + timedelta(hours=2)).timestamp()


def test_steps_with_times_are_read_and_merged_by_start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    _write_step(a, 0, _params("plan", 0, 5, workflow="create_plan"))
    _write_step(a, 1, _params("review", 20, 30, status="failed"))
    _write_step(b, 0, _params("fix", 10, 12, status="killed"))
    _patch_runs(monkeypatch, _run(a), _run(b, run_id="r2"))

    part = load_llm_part("job", 7, BUILD_END)

    assert part.error is None
    assert part.store == STORE
    assert [s.name for s in part.steps] == ["plan", "fix", "review"]
    plan = part.steps[0]
    assert plan.workflow == "create_plan"
    assert plan.start == T0
    assert plan.end == T0 + timedelta(minutes=5)
    assert plan.status == "finished"
    assert plan.start is not None and plan.start.tzinfo is not None
    assert [s.status for s in part.steps] == ["finished", "killed", "failed"]


def test_step_without_times_sorts_after_timed_steps(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    _write_step(folder, 0, _params(None, status=None))
    _write_step(folder, 1, _params("late", 50, 60))
    _patch_runs(monkeypatch, _run(folder))

    part = load_llm_part("job", 7, BUILD_END)

    assert [s.name for s in part.steps] == ["late", "step 0"]
    untimed = part.steps[1]
    assert untimed.start is None
    assert untimed.end is None


def test_open_step_ends_at_run_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    _write_step(folder, 0, _params("open", 10, status=None))
    run_end = T0 + timedelta(minutes=30)
    _patch_runs(monkeypatch, _run(folder, end_ms=int(run_end.timestamp() * 1000)))

    step = load_llm_part("job", 7, BUILD_END).steps[0]

    assert step.end == run_end
    assert step.status == NO_END_TIME


def test_open_step_without_run_end_ends_at_build_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    _write_step(folder, 0, _params("open", 10, status=None))
    _patch_runs(monkeypatch, _run(folder))

    step = load_llm_part("job", 7, BUILD_END).steps[0]

    assert step.end == datetime.fromtimestamp(BUILD_END, UTC)
    assert step.status == NO_END_TIME


def test_open_step_of_resumed_run_ends_at_build_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    _write_step(folder, 0, _params("open", 10, status=None))
    early_end = T0 + timedelta(minutes=5)
    _patch_runs(monkeypatch, _run(folder, end_ms=int(early_end.timestamp() * 1000)))

    step = load_llm_part("job", 7, BUILD_END).steps[0]

    assert step.end == datetime.fromtimestamp(BUILD_END, UTC)
    assert step.status == NO_END_TIME


def test_tool_calls_from_streamed_trace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    trace = [
        {"type": "tool_use_start", "name": "read_file", "tool_use_id": "u1"},
        {"type": "tool_result", "tool_use_id": "u1"},
        {
            "type": "tool_use_start",
            "name": "edit_file",
            "tool_use_id": "u2",
            "ts": _iso(1),
        },
        {"type": "tool_result", "tool_use_id": "u2", "ts": _iso(1.5)},
        {
            "type": "tool_use_start",
            "name": "save_file",
            "tool_use_id": "u3",
            "ts": _iso(2),
        },
    ]
    _write_step(folder, 0, _params("s", 0, 5), trace)
    _patch_runs(monkeypatch, _run(folder))

    tools = load_llm_part("job", 7, BUILD_END).steps[0].tools

    assert tools == (
        ToolCall("read_file", None, None),
        ToolCall("edit_file", T0 + timedelta(minutes=1), timedelta(seconds=30)),
        ToolCall("save_file", T0 + timedelta(minutes=2), None),
    )


def test_no_tool_calls_without_trace_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    _write_step(folder, 0, _params("s", 0, 5))
    _patch_runs(monkeypatch, _run(folder))

    assert load_llm_part("job", 7, BUILD_END).steps[0].tools == ()


def test_tool_calls_from_blocking_trace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "a"
    trace = [
        {"name": "read_file", "args": {"path": "a"}, "result": "x"},
        {"name": "run_pytest_check", "args": {}, "result": "ok"},
    ]
    _write_step(folder, 0, _params("s", 0, 5), trace)
    _patch_runs(monkeypatch, _run(folder))

    tools = load_llm_part("job", 7, BUILD_END).steps[0].tools

    assert tools == (
        ToolCall("read_file", None, None),
        ToolCall("run_pytest_check", None, None),
    )


def test_loaded() -> None:
    assert LlmPart((), None, STORE).loaded
    assert not LlmPart((), "MLflow DB missing", STORE).loaded
    assert not LlmPart((), None, None).loaded
    assert is_loaded(None, STORE)
    assert not is_loaded(None, None)


def test_problem_gives_empty_part(monkeypatch: pytest.MonkeyPatch) -> None:
    found = BuildRuns(
        store=STORE,
        runs=(),
        problem=StoreProblem("no_runs", "no MLflow runs for this build in x"),
    )
    monkeypatch.setattr(build_llm, "find_build_runs", lambda job, number: found)

    part = load_llm_part("job", 7, BUILD_END)

    assert part == LlmPart((), "no MLflow runs for this build in x", STORE)
    assert not part.loaded


def test_llm_intervals_skip_untimed_steps() -> None:
    timed = LlmStep("a", None, T0, T0 + timedelta(minutes=1), "finished", tools=())
    untimed = LlmStep("b", None, None, None, None, tools=())
    part = LlmPart((timed, untimed), None, STORE)

    assert llm_intervals(part) == [(T0.timestamp(), T0.timestamp() + 60.0)]


def test_place_picks_innermost_phase() -> None:
    phases = [(0.0, 100.0, 0), (10.0, 50.0, 1), (60.0, 70.0, 1)]

    assert place(20.0, phases) == 2
    assert place(80.0, phases) == 1


def test_place_outside_every_phase_is_top_level() -> None:
    assert place(200.0, [(0.0, 100.0, 0)]) == 0
    assert place(5.0, []) == 0
