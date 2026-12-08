"""Tests for the LLM timing reconstruction, classification and joins."""

import importlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.jenkins_operations import BuildInfo

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_extract = importlib.import_module("extract_llm_timing")
_common = importlib.import_module("_llm_timing_common")
_join = importlib.import_module("_jenkins_join")
_sources = importlib.import_module("_sources")

classify_prompt = _common.classify_prompt
tool_bucket = _common.tool_bucket
join_builds = _join.join_builds
server_check_spans = _sources.server_check_spans
analyse_turn = _extract.analyse_turn
exclusive_seconds = _extract.exclusive_seconds
split_turns = _extract.split_turns
_resolve_review_kind = _extract._resolve_review_kind

T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)


def _ts(seconds: float) -> str:
    return (T0 + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize(
    ("name", "bucket"),
    [
        ("mcp__mcp-tools-py__run_pytest_check", "pytest"),
        ("mcp__mcp-workspace__read_file", "read"),
        ("mcp__mcp-workspace__edit_file", "write"),
        ("mcp__mcp-workspace__github_issue_view", "github"),
        ("Read", "read"),
        ("mcp__x__brand_new_tool", "other:brand_new_tool"),
    ],
)
def test_tool_bucket(name: str, bucket: str) -> None:
    assert tool_bucket(name) == bucket


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        (
            "Implement ONE step from the task tracker.\n...",
            ("implement", "implement_step"),
        ),
        ("  ## Implementation Plan Request\nx", ("create_plan", "3_write_plan")),
        ("You are a technical lead triaging a review. ...", ("review_?", "triage")),
        ("/issue_analyse 12", ("interactive", "/issue_analyse")),
        ("Something new\nmore", ("other", "Something new")),
    ],
)
def test_classify_prompt(prompt: str, expected: tuple[str, str]) -> None:
    assert classify_prompt(prompt) == expected


def test_exclusive_seconds_tool_wins_and_parallel_tools_share() -> None:
    intervals = [
        (0.0, 10.0, "llm_text"),
        (5.0, 15.0, "tool:pytest"),  # overlaps the model for 5 s
        (12.0, 14.0, "tool:read"),  # parallel with pytest for 2 s
    ]
    result = exclusive_seconds(intervals, 0.0, 20.0)
    assert result["llm_text"] == pytest.approx(5.0)
    assert result["tool:pytest"] == pytest.approx(8.0 + 1.0)
    assert result["tool:read"] == pytest.approx(1.0)
    assert result["harness"] == pytest.approx(5.0)
    assert sum(result.values()) == pytest.approx(20.0)


def _assistant(
    ts: float, ref: str, block: dict[str, Any], **extra: Any
) -> dict[str, Any]:
    return {
        "type": "assistant",
        "timestamp": _ts(ts),
        "requestRef": ref,
        "message": {"id": ref, "content": [block], "usage": {"output_tokens": 10}},
        "gitBranch": "1234-some-feature",
        **extra,
    }


def _tool_result(ts: float, tool_id: str, text: str = "ok") -> dict[str, Any]:
    return {
        "type": "user",
        "timestamp": _ts(ts),
        "message": {
            "content": [
                {"type": "tool_result", "tool_use_id": tool_id, "content": text}
            ]
        },
    }


def _session() -> list[dict[str, Any]]:
    """One turn: start-up, thinking, two tool calls issued together, a reply."""
    pytest_input = {"extra_args": ["-n", "auto"]}
    return [
        {"type": "queue-operation", "operation": "enqueue", "timestamp": _ts(0)},
        {
            "type": "user",
            "timestamp": _ts(2),
            "message": {"content": "Implement ONE step from the task tracker."},
        },
        {"type": "api-request", "id": "r1", "timestamp": _ts(3)},
        _assistant(
            5, "r1", {"type": "thinking", "thinking": ""}, thinkingDurationMs=1000
        ),
        _assistant(
            7,
            "r1",
            {
                "type": "tool_use",
                "id": "a",
                "name": "mcp__t__run_pytest_check",
                "input": pytest_input,
            },
            toolInputStreamMs=500,
        ),
        _assistant(
            8,
            "r1",
            {"type": "tool_use", "id": "b", "name": "mcp__t__read_file", "input": {}},
            toolInputStreamMs=500,
        ),
        _tool_result(37, "a", '{"result":"Pytest check completed. 3 passed"}'),
        _tool_result(38, "b"),  # queued behind pytest: runs 37 -> 38
        {"type": "api-request", "id": "r2", "timestamp": _ts(39)},
        _assistant(41, "r2", {"type": "text", "text": "done"}),
    ]


def test_split_turns_starts_turn_at_queue_operation() -> None:
    turns = split_turns(_session())
    assert len(turns) == 1
    assert turns[0][0]["type"] == "queue-operation"


def test_analyse_turn_rebuilds_timeline() -> None:
    turns = split_turns(_session())
    result = analyse_turn(turns[0], "s1", Path("s1.jsonl"))
    assert result is not None
    row, api_rows, tool_rows = result

    assert (row["workflow"], row["step"], row["issue"]) == (
        "implement",
        "implement_step",
        "1234",
    )
    assert row["wall_s"] == pytest.approx(41.0)
    assert row["t:cli_startup"] == pytest.approx(2.0)
    assert row["t:llm_ttft"] == pytest.approx(1.0)  # 3 -> 4 (thinking starts at 5 - 1)
    assert row["t:llm_thinking"] == pytest.approx(1.0)
    assert row["t:tool:pytest"] == pytest.approx(30.0)  # 7 -> 37
    assert row["t:tool:read"] == pytest.approx(1.0)  # queued, then 37 -> 38
    assert sum(v for k, v in row.items() if k.startswith("t:")) == pytest.approx(41.0)

    by_tool = {r["bucket"]: r for r in tool_rows}
    assert by_tool["read"]["queued_s"] == pytest.approx(29.0)
    assert by_tool["pytest"]["args"] == json.dumps({"extra_args": ["-n", "auto"]})
    assert by_tool["pytest"]["result_head"] == "Pytest check completed. 3 passed"
    assert row["out_of_order"] == 0
    # A text block has no duration field, so a text-first response folds its
    # time to first output into llm_text (ttft 0).
    assert [r["ttft_s"] for r in api_rows] == [pytest.approx(1.0), pytest.approx(0.0)]
    assert row["t:llm_text"] == pytest.approx(2.0)


def test_resolve_review_kind_uses_last_reviewer_on_branch() -> None:
    turns = [
        {
            "start": "2026-12-01T10:00:00",
            "workflow": "review_plan",
            "branch": "b",
            "session_id": "s1",
        },
        {
            "start": "2026-12-01T10:05:00",
            "workflow": "review_?",
            "branch": "b",
            "session_id": "s2",
        },
        {
            "start": "2026-12-01T10:06:00",
            "workflow": "review_?",
            "branch": "c",
            "session_id": "s3",
        },
    ]
    _resolve_review_kind(turns)
    assert [t["workflow"] for t in turns] == [
        "review_plan",
        "review_plan",
        "review_unknown",
    ]


def _build(number: int, name: str, start: datetime, minutes: float) -> BuildInfo:
    return BuildInfo(
        job_path="W/Executor",
        folder="W",
        job_name="Executor",
        number=number,
        status="success",
        timestamp=start,
        duration_ms=int(minutes * 60_000),
        url="",
        display_name=name,
    )


def test_join_builds_matches_issue_and_time_window() -> None:
    local = T0.astimezone().replace(tzinfo=None)
    turns: list[dict[str, Any]] = [
        {
            "start": (local + timedelta(minutes=5)).isoformat(),
            "issue": "1234",
            "wall_s": "60",
        },
        {
            "start": (local + timedelta(minutes=50)).isoformat(),
            "issue": "1234",
            "wall_s": "60",
        },
        {
            "start": (local + timedelta(minutes=5)).isoformat(),
            "issue": "999",
            "wall_s": "60",
        },
    ]
    builds = [
        _build(7, "mcp_coder - #1234 - implement - #7", T0, 30),
        _build(
            8, "other-repo - #1234 - create-pr - #8", T0 + timedelta(minutes=45), 10
        ),
    ]
    rows = join_builds(builds, turns)
    assert (turns[0]["repo"], turns[0]["build"], turns[0]["jenkins_workflow"]) == (
        "mcp_coder",
        7,
        "implement",
    )
    assert (turns[1]["repo"], turns[1]["build"]) == ("other-repo", 8)
    assert "build" not in turns[2]
    first = next(r for r in rows if r["build"] == 7)
    assert first["llm_wall_s"] == pytest.approx(60.0)
    assert first["outside_llm_s"] == pytest.approx(30 * 60 - 60)


def test_server_check_spans_pairs_start_and_completion() -> None:
    def line(ts: str, message: str, **fields: Any) -> str:
        return json.dumps({"asctime": ts, "message": message, "module": "m", **fields})

    log = "\n".join(
        [
            line("2026-12-08 11:42:31,862", "Starting mypy check"),
            line("2026-12-08 11:43:29,496", "Mypy check completed", issues_found=False),
            "not json",
            line("2026-12-08 11:43:43,150", "Starting pytest check"),
        ]
    )
    spans = server_check_spans(log)
    assert [(s[2], round(s[1] - s[0], 3)) for s in spans] == [
        ("mypy", 57.634),
        ("pytest", 0.0),
    ]
    assert '"issues_found": false' in spans[0][3]
    assert "no completion line" in spans[1][3]
