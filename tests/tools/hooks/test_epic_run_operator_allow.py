"""Unit tests for tools/hooks/epic_run_operator_allow.py.

The script is loaded by file path: ``tools/hooks/`` is not a package.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

_HOOK_PY = (
    Path(__file__).resolve().parents[3]
    / "tools"
    / "hooks"
    / "epic_run_operator_allow.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("epic_run_operator_allow", _HOOK_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = _load()

_BARE = "mcp-coder gh-tool merge-pr 12"
_MERGE_PR = f"{_BARE} > .scratch/merge_pr_12.log 2>&1"


def _bash(command: object) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": "mcp__mcp-workspace__git_branch", "tool_input": {"name": "x"}},
        {"tool_name": "mcp__mcp-workspace__git_branch_delete", "tool_input": {}},
        {"tool_name": "mcp__mcp-workspace__github_issue_set_status"},
        _bash(_MERGE_PR),
    ],
)
def test_decide_allows(payload: dict[str, object]) -> None:
    assert hook.decide(payload) == hook.ALLOW


@pytest.mark.parametrize(
    "payload",
    [
        _bash(_BARE),
        _bash(f"{_BARE} > .scratch/merge_pr_13.log 2>&1"),
        _bash(f"{_BARE} > /tmp/merge_pr_12.log 2>&1"),
        _bash(f"{_BARE} > .scratch/../x.log 2>&1"),
        _bash(f"{_BARE} > .scratch/merge_pr_12.log"),
        _bash(f"{_BARE} >> .scratch/merge_pr_12.log 2>&1"),
        _bash(f"{_MERGE_PR}; rm -rf x"),
        _bash(f"{_MERGE_PR}\nrm -rf x"),
        _bash(f"{_MERGE_PR}\n"),
        _bash("gh pr merge 12"),
        _bash(f"{_BARE} --project-dir x > .scratch/merge_pr_12.log 2>&1"),
        _bash(f"{_MERGE_PR} --project-dir x"),
        _bash("mcp-coder gh-tool merge-pr ١٢ > .scratch/merge_pr_١٢.log 2>&1"),
        {"tool_name": "Bash"},
        _bash(12),
        {"tool_name": "Bash", "tool_input": "mcp-coder gh-tool merge-pr 12"},
        {"tool_name": "mcp__mcp-workspace__git_push", "tool_input": {}},
        [],
    ],
)
def test_decide_abstains(payload: object) -> None:
    assert hook.decide(payload) is None


def _run_main(
    raw: bytes, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    code = hook.main()
    return code, capsys.readouterr().out


def test_main_allowed_payload_prints_allow(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = json.dumps(_bash(_MERGE_PR)).encode("utf-8")
    code, out = _run_main(raw, monkeypatch, capsys)
    assert code == 0
    assert json.loads(out) == hook.ALLOW


def test_main_refused_payload_prints_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = json.dumps(_bash("gh pr merge 12")).encode("utf-8")
    code, out = _run_main(raw, monkeypatch, capsys)
    assert code == 0
    assert out == ""


@pytest.mark.parametrize("raw", [b"{", b"\xff"])
def test_main_unreadable_input_prints_nothing(
    raw: bytes, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run_main(raw, monkeypatch, capsys)
    assert code == 0
    assert out == ""
