"""Tests for the LLM timing reconstruction, classification and joins."""

import importlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_extract = importlib.import_module("extract_llm_timing")
_common = importlib.import_module("_llm_timing_common")
_join = importlib.import_module("_jenkins_join")
_sources = importlib.import_module("_sources")
_log_input = importlib.import_module("_log_input")

classify_prompt = _common.classify_prompt
tool_bucket = _common.tool_bucket
join_builds = _join.join_builds
server_check_spans = _sources.server_check_spans
analyse_turn = _extract.analyse_turn
exclusive_seconds = _extract.exclusive_seconds
split_turns = _extract.split_turns
_resolve_review_kind = _extract._resolve_review_kind
_pytest_columns = _extract._pytest_columns
load_entries = _extract.load_entries
Skipped = _log_input.Skipped

T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)

# The unit filter of the project's pytest rule: longer than the 200 chars the
# ``args`` column keeps, so test paths after it are cut from ``args``.
UNIT = (
    "not git_integration and not claude_cli_integration and not copilot_cli_integration"
    " and not install_integration and not jenkins_integration"
    " and not langchain_integration and not llm_integration and not mlflow_integration"
    " and not setup_integration and not textual_integration"
    " and not hub_probe_integration and not hub_ui_integration"
)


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
    assert (by_tool["pytest"]["test_paths"], by_tool["pytest"]["pytest_kind"]) == (
        False,
        "other",
    )
    assert (by_tool["read"]["test_paths"], by_tool["read"]["pytest_kind"]) == ("", "")
    assert row["out_of_order"] == 0
    # A text block has no duration field, so a text-first response folds its
    # time to first output into llm_text (ttft 0).
    assert [r["ttft_s"] for r in api_rows] == [pytest.approx(1.0), pytest.approx(0.0)]
    assert row["t:llm_text"] == pytest.approx(2.0)


@pytest.mark.parametrize(
    ("tool_input", "expected"),
    [
        ({"extra_args": ["-m", UNIT, "tests/utils/test_x.py"]}, (True, "targeted")),
        (
            {"markers": [UNIT], "extra_args": ["tests/utils/test_x.py"]},
            (True, "targeted"),
        ),
        (
            {"markers": [UNIT], "extra_args": ["tests/test_x.py::test_a"]},
            (True, "targeted"),
        ),
        (
            {"markers": [UNIT], "extra_args": ["C:\\repo\\tests\\test_x.py"]},
            (False, "unit_suite"),
        ),
        (
            {"markers": [UNIT], "extra_args": ["/repo/tests/test_x.py"]},
            (False, "unit_suite"),
        ),
        (
            {"markers": [UNIT], "extra_args": ["--deselect", "tests/x.py::t"]},
            (False, "unit_suite"),
        ),
        (
            {"markers": [UNIT], "extra_args": ["--deselect=tests/x.py::t"]},
            (False, "unit_suite"),
        ),
        ({"extra_args": ["-n", "auto", "-m", UNIT]}, (False, "unit_suite")),
        ({"markers": ["git_integration"]}, (False, "other")),
        ({"markers": [UNIT], "extra_args": ["-k", "parse"]}, (False, "other")),
        ({"extra_args": ["-n", "auto"]}, (False, "other")),
        ({"extra_args": "tests/x.py"}, (False, "other")),
    ],
    ids=[
        "m_filter_and_path",
        "markers_and_path",
        "node_id",
        "absolute_windows_path",
        "absolute_posix_path",
        "deselect_two_tokens",
        "deselect_one_token",
        "m_filter_no_path",
        "integration_only",
        "k_expression",
        "unfiltered",
        "non_list_extra_args",
    ],
)
def test_pytest_columns(tool_input: dict[str, Any], expected: tuple[bool, str]) -> None:
    row = _pytest_columns("pytest", tool_input)
    assert (row["test_paths"], row["pytest_kind"]) == expected


def test_pytest_columns_empty_for_other_buckets() -> None:
    assert _pytest_columns("read", {"extra_args": ["tests/x.py"]}) == {
        "test_paths": "",
        "pytest_kind": "",
    }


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


def test_load_entries_counts_broken_and_non_object_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "s1.jsonl"
    path.write_text(
        '{"type": "user"}\n\n{broken\n[1]\n{"isSidechain": true}\n   \n',
        encoding="utf-8",
    )
    with Skipped() as skipped:
        entries = load_entries(path, skipped)

    assert entries == [{"type": "user"}]
    assert capsys.readouterr().err == (
        "Warning: 2 line(s) left out (invalid JSON: 1, not a JSON object: 1)"
        " in s1.jsonl\n"
    )


def test_load_entries_keeps_u2028_and_invalid_utf8(tmp_path: Path) -> None:
    path = tmp_path / "s1.jsonl"
    path.write_bytes('{"a": "x\u2028y"}\n{"b": "'.encode() + b'\xff"}\n')
    skipped = Skipped()

    assert load_entries(path, skipped) == [{"a": "x\u2028y"}, {"b": "\ufffd"}]
    assert skipped.count(expected=False) == 0


def test_load_entries_names_unreadable_transcript(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "gone.jsonl"
    with Skipped() as skipped:
        assert load_entries(path, skipped) == []

    assert capsys.readouterr().err == (
        "Warning: 1 file(s) left out (FileNotFoundError: 1) in gone.jsonl\n"
    )


def test_main_reports_dropped_turns_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "projects" / "repo"
    project.mkdir(parents=True)
    prompt = {"type": "user", "message": {"content": "Do it."}}
    for name in ("s1.jsonl", "s2.jsonl"):
        (project / name).write_text(json.dumps(prompt) + "\n", encoding="utf-8")

    code = _extract.main(
        [
            "--projects-root",
            str(tmp_path / "projects"),
            "--project-glob",
            "*",
            "--output",
            str(tmp_path / "out"),
        ]
    )

    assert code == 0
    assert capsys.readouterr().err == (
        "Warning: 2 turn(s) left out (no readable prompt timestamp: 2)"
        " in s1.jsonl, s2.jsonl\n"
    )


def test_server_check_spans_pairs_start_and_completion() -> None:
    def line(ts: str, message: str, **fields: Any) -> str:
        return json.dumps({"asctime": ts, "message": message, "module": "m", **fields})

    log = "\n".join(
        [
            line("2026-12-08 11:42:31,862", "Starting mypy check"),
            line(
                "2026-12-08 11:43:29,496",
                "Mypy check completed",
                issues_found=False,
                timestamp="2026-12-08T10:43:29.496000+00:00",
            ),
            "not json",
            line("2026-12-08 11:43:43,150", "Starting pytest check"),
        ]
    )
    spans = server_check_spans(log, Path("server.log"), Skipped())
    assert [(s[2], round(s[1] - s[0], 3)) for s in spans] == [
        ("mypy", 57.634),
        ("pytest", 0.0),
    ]
    assert '"issues_found": false' in spans[0][3]
    assert "timestamp" not in spans[0][3]
    assert "no completion line" in spans[1][3]


def _server_line(ts: str, message: str) -> str:
    return json.dumps({"asctime": ts, "message": message}, ensure_ascii=False)


_CHECK_LINES = [
    _server_line("2026-12-08 11:42:31,000", "Starting mypy check"),
    _server_line("2026-12-08 11:42:41,000", "Mypy check completed"),
]


def test_server_check_spans_ignores_plain_text_and_other_records(
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = "\n".join(
        [
            "Traceback (most recent call last):",
            '  File "x.py", line 1',
            "",
            _server_line("2026-12-08 11:42:30,000", "Server started"),
            *_CHECK_LINES,
        ]
    )
    with Skipped() as skipped:
        spans = server_check_spans(log, Path("server.log"), skipped)

    assert [(s[2], s[1] - s[0]) for s in spans] == [("mypy", pytest.approx(10.0))]
    assert capsys.readouterr().err == ""


def test_server_check_spans_counts_broken_and_undated_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = "\n".join(
        [
            _CHECK_LINES[0],
            "{broken",
            '{"message": "Starting pytest check"}',
            _CHECK_LINES[1],
        ]
    )
    with Skipped() as skipped:
        spans = server_check_spans(log, Path("logs/server.log"), skipped)

    assert spans == server_check_spans(
        "\n".join(_CHECK_LINES), Path("server.log"), Skipped()
    )
    assert capsys.readouterr().err == (
        "Warning: 2 line(s) left out (invalid JSON: 1, no usable asctime: 1)"
        " in server.log\n"
    )


def test_server_check_spans_keeps_u2028_in_a_message() -> None:
    log = "\n".join(
        [
            _server_line("2026-12-08 11:42:31,000", "Starting mypy check"),
            _server_line("2026-12-08 11:42:41,000", "Mypy check completed\u2028{x"),
        ]
    )
    skipped = Skipped()
    spans = server_check_spans(log, Path("server.log"), skipped)

    assert [(s[2], s[1] - s[0]) for s in spans] == [("mypy", pytest.approx(10.0))]
    assert skipped.count(expected=False) == 0


def test_build_timeline_main_reports_broken_server_logs_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    build_timeline = importlib.import_module("build_timeline")
    client = MagicMock()
    client.get_build.return_value = _build(7, "repo - #1 - implement - #7", T0, 30)
    client.get_build_artifacts.return_value = [
        "repo/logs/mcp_tools_py_a.log",
        "repo/logs/mcp_tools_py_b.log",
    ]
    client.get_console_output.return_value = ""
    client.download_artifact.return_value = b"{broken\n"
    monkeypatch.setattr(build_timeline, "create_jenkins_client", lambda: client)
    monkeypatch.setattr(build_timeline, "resolve_job", lambda job: "W/Executor")

    code = build_timeline.main(["7", "--input", str(tmp_path)])

    assert code == 0
    assert capsys.readouterr().err == (
        "Warning: 2 line(s) left out (invalid JSON: 2)"
        " in mcp_tools_py_a.log, mcp_tools_py_b.log\n"
    )
