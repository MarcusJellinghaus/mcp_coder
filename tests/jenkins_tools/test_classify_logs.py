"""Tests for mcp_coder.jenkins_tools.classify_logs and tools/jenkins_issue_patterns.toml."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from mcp_coder.jenkins_tools import classify_logs
from mcp_coder.jenkins_tools.classify_logs import Patterns

PATTERNS = Path(__file__).resolve().parents[2] / "tools" / "jenkins_issue_patterns.toml"

_BLOCKED = "Category: implementation_blocked\nBlocked marker found: {reason}\n"
_VERSIONS_LOG = """\
 + mcp-workspace==0.1.13
 - mcp-workspace==0.1.13
 + mcp-workspace==0.1.14.dev32+g9b084c1fe (from git+https://example.com)
mcp-coder 0.1.21.dev176+gd6e37e8da
mcp-tools-py 0.1.11.dev27+gc46e470a1
> call C:\\\\Jenkins\\\\scripts\\\\run-mcp-command.bat "command.bat"
mcp-coder 0.1.21.dev146+ge89a08dcf
mcp-workspace 0.1.14.dev29+gf43580bc2
mcp-tools-py 0.1.11.dev27+gc46e470a1
mcp-coder 9.9.9
mcp-coder gh-tool set-status status-failed
"""
_PYPI_ERROR = "error: Failed to fetch: `https://pypi.org/simple/flask-cors/`\n"
_CACHE_ERROR = (
    "error: Failed to write to the client cache\n"
    "  Caused by: Failed to persist temporary file to "
    "C:\\Users\\builder\\AppData\\Local\\uv\\cache\\simple-v14\\pypi\\starlette.rkyv: "
    "Access is denied. (os error 5)\n"
)
_RETRY = "--- uv failed with a transient error ({}); retrying once in 10 s\n"
_RETRY_OK = "--- uv retry succeeded\n"
_NO_STATUS = "PIPE-NO-STATUS-ON-PRE-WORKFLOW-FAILURE"


@pytest.fixture(name="patterns", scope="module")
def fixture_patterns() -> Patterns:
    """The real patterns file, compiled."""
    return classify_logs.load_patterns(PATTERNS)


def test_patterns_file_ids_are_unique(patterns: Patterns) -> None:
    ids = [i for i, _ in patterns.signatures] + [i for i, _ in patterns.blocked_reasons]
    assert len(ids) == len(set(ids))


def test_classify_signature(patterns: Patterns) -> None:
    text = "ERROR: Maximum checkout retry attempts reached\n"
    assert classify_logs.classify(text, patterns) == [
        "PIPE-LOCKED-VENV-BLOCKS-CHECKOUT",
        "PIPE-NO-STATUS-ON-PRE-WORKFLOW-FAILURE",
    ]


def test_classify_tracker_invalid(patterns: Patterns) -> None:
    text = "Stage: Task tracker validation\n"
    assert "MC-IMPL-TRACKER-INVALID" in classify_logs.classify(text, patterns)


def test_classify_no_match(patterns: Patterns) -> None:
    assert classify_logs.classify("all good\n", patterns) == []


@pytest.mark.parametrize(
    ("error", "env_id"),
    [
        (_PYPI_ERROR, "ENV-PYPI-NETWORK"),
        (_CACHE_ERROR, "ENV-UV-ACCESS-DENIED-CACHE"),
    ],
)
def test_classify_recovered_uv_retry_has_no_status_id(
    patterns: Patterns, error: str, env_id: str
) -> None:
    text = error + _RETRY.format(env_id) + _RETRY_OK
    ids = classify_logs.classify(text, patterns)
    assert env_id in ids
    assert "MC-INSTALL-UV-RETRY" in ids
    assert "MC-INSTALL-UV-RETRY-OK" in ids
    assert _NO_STATUS not in ids


def test_classify_failed_uv_retry_keeps_no_status_id(patterns: Patterns) -> None:
    text = _PYPI_ERROR * 2 + _RETRY.format("ENV-PYPI-NETWORK")
    ids = classify_logs.classify(text, patterns)
    assert "MC-INSTALL-UV-RETRY" in ids
    assert _NO_STATUS in ids


def test_retry_line_matches_no_env_signature(patterns: Patterns) -> None:
    text = _RETRY.format("ENV-PYPI-NETWORK")
    assert classify_logs.classify(text, patterns) == ["MC-INSTALL-UV-RETRY"]


@pytest.mark.parametrize(
    ("reason", "sub_type"),
    [
        ("move_symbol timed out", "MC-BLOCKED-MOVE-SYMBOL"),
        ("run_format_code reformatted 85 files", "MC-BLOCKED-FORMATTER-CHURN"),
        ("The Bash tool is disabled", "MC-BLOCKED-NO-SHELL"),
        ("Unrelated test fails", "MC-BLOCKED-UNRELATED-TEST-FAIL"),
        ("something new", "MC-BLOCKED-OTHER"),
    ],
)
def test_classify_blocked_reason(
    patterns: Patterns, reason: str, sub_type: str
) -> None:
    text = _BLOCKED.format(reason=reason)
    assert classify_logs.classify(text, patterns) == [
        "MC-IMPL-BLOCKED",
        sub_type,
    ]


def test_classify_blocked_first_reason_wins(patterns: Patterns) -> None:
    text = _BLOCKED.format(reason="move_symbol failed, unrelated test also fails")
    assert classify_logs.classify(text, patterns)[-1] == "MC-BLOCKED-MOVE-SYMBOL"


def test_extract_versions(patterns: Patterns) -> None:
    assert classify_logs.extract_versions(_VERSIONS_LOG, patterns) == {
        "venv_mcp-workspace": "0.1.14.dev32+g9b084c1fe",
        "venv_mcp-coder": "0.1.21.dev176+gd6e37e8da",
        "venv_mcp-tools-py": "0.1.11.dev27+gc46e470a1",
        "tool_mcp-coder": "0.1.21.dev146+ge89a08dcf",
        "tool_mcp-workspace": "0.1.14.dev29+gf43580bc2",
        "tool_mcp-tools-py": "0.1.11.dev27+gc46e470a1",
    }


def test_extract_versions_without_marker(patterns: Patterns) -> None:
    assert classify_logs.extract_versions("mcp-coder 1.0\n", patterns) == {
        "venv_mcp-coder": "1.0"
    }


def test_version_mismatch(patterns: Patterns) -> None:
    versions = classify_logs.extract_versions(_VERSIONS_LOG, patterns)
    assert (
        classify_logs.version_mismatch(versions, patterns.packages)
        == "mcp-coder;mcp-workspace"
    )


@pytest.mark.parametrize(
    ("display_name", "repo"),
    [
        ("mcp_coder - #1346 - implement - #2559", "mcp_coder"),
        ("#5", ""),
        ("mcp_coder - feature/x - coordinator-test - #7", "mcp_coder"),
    ],
)
def test_target_repo(display_name: str, repo: str) -> None:
    assert classify_logs.target_repo(display_name) == repo


def _write_index(logdir: Path, logs: dict[str, tuple[str, str]]) -> None:
    """Write logs and an index.csv; logs maps file name to (display_name, text)."""
    with (logdir / "index.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("file", "display_name", "number", "timestamp"))
        for number, (name, (display_name, text)) in enumerate(logs.items(), 1):
            (logdir / name).write_text(text, encoding="utf-8")
            writer.writerow((name, display_name, number, f"2026-10-0{number}T00:00"))


def test_main_tags_index_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_index(
        tmp_path,
        {
            "a.txt": ("mcp_coder - #1 - implement - #1", _VERSIONS_LOG),
            "b.txt": (
                "AutoRunner - #2 - create-plan - #2",
                "No `project` table found in pyproject.toml\n",
            ),
        },
    )
    assert (
        classify_logs.main(["--logdir", str(tmp_path)], default_patterns=PATTERNS) == 0
    )

    with (tmp_path / "index.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["repo"] == "mcp_coder"
    assert rows[0]["issue_identified"] == ""
    assert rows[0]["tool_mcp-coder"] == "0.1.21.dev146+ge89a08dcf"
    assert rows[0]["version_mismatch"] == "mcp-coder;mcp-workspace"
    assert rows[1]["issue_identified"] == (
        "PIPE-UV-SYNC-NON-PROJECT;PIPE-NO-STATUS-ON-PRE-WORKFLOW-FAILURE"
    )
    out = capsys.readouterr().out
    assert "2 logs, 1 classified" in out
    assert "Unsupported repos: AutoRunner (1 logs):" in out
    assert "Unmatched (1):\n  a.txt" in out


def test_main_rerun_keeps_columns(tmp_path: Path) -> None:
    _write_index(tmp_path, {"a.txt": ("x - #1 - implement - #1", "nothing\n")})
    argv = ["--logdir", str(tmp_path)]
    assert classify_logs.main(argv, default_patterns=PATTERNS) == 0
    first = (tmp_path / "index.csv").read_text(encoding="utf-8")
    assert classify_logs.main(argv, default_patterns=PATTERNS) == 0
    assert (tmp_path / "index.csv").read_text(encoding="utf-8") == first


def test_main_missing_index(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        classify_logs.main(["--logdir", str(tmp_path)], default_patterns=PATTERNS) == 1
    )
    assert "Error reading or writing logs" in capsys.readouterr().err


def test_main_bad_patterns(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text("[[signature]]\nid = 'X'\nregex = '('\n", encoding="utf-8")
    assert classify_logs.main(["--patterns", str(bad)]) == 1
    assert "Error loading patterns" in capsys.readouterr().err


def test_main_without_default_requires_patterns(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        classify_logs.main(["--logdir", str(tmp_path)])
    assert exc_info.value.code == 2
