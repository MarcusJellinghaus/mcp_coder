"""Tests for the tools/jenkins_*.py launchers that delegate to mcp_coder.jenkins_tools."""

from __future__ import annotations

import importlib
import runpy
from pathlib import Path
from typing import Any

import pytest

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"


@pytest.mark.parametrize(
    ("script", "module"),
    [
        ("jenkins_builds.py", "mcp_coder.jenkins_tools.builds"),
        ("jenkins_download_logs.py", "mcp_coder.jenkins_tools.download_logs"),
        ("jenkins_download_log.py", "mcp_coder.jenkins_tools.download_log"),
    ],
)
def test_launcher_exits_with_main_return_code(
    script: str, module: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_main(*_args: Any, **_kwargs: Any) -> int:
        return 7

    monkeypatch.setattr(importlib.import_module(module), "main", fake_main)
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(TOOLS_DIR / script), run_name="__main__")
    assert exc_info.value.code == 7


def test_classify_launcher_passes_patterns_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {}

    def fake_main(*_args: Any, **kwargs: Any) -> int:
        recorded.update(kwargs)
        return 7

    monkeypatch.setattr(
        importlib.import_module("mcp_coder.jenkins_tools.classify_logs"),
        "main",
        fake_main,
    )
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(TOOLS_DIR / "jenkins_classify_logs.py"), run_name="__main__")
    assert exc_info.value.code == 7
    default_patterns = recorded["default_patterns"]
    assert default_patterns.name == "jenkins_issue_patterns.toml"
    assert default_patterns.is_file()


def test_watch_launcher_calls_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run() -> None:
        raise SystemExit(4)

    monkeypatch.setattr(
        importlib.import_module("mcp_coder.jenkins_tools.watch_cli"), "run", fake_run
    )
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_path(str(TOOLS_DIR / "jenkins_watch.py"), run_name="__main__")
    assert exc_info.value.code == 4
