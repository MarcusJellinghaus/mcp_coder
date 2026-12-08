"""Tests for the Markdown report of ``llm_time_report.py``."""

import importlib
from pathlib import Path

from tests.tools.workflow_timing.test_analyze_llm_timing import _write_csvs

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
llm_time_report = importlib.import_module("llm_time_report")


def test_report_shows_pytest_split_without_jenkins(tmp_path: Path) -> None:
    _write_csvs(tmp_path)
    argv = ["--output", str(tmp_path), "--skip-extract", "--no-jenkins"]
    assert llm_time_report.main(argv) == 0

    reports = list(tmp_path.glob("llm_time_report_*.md"))
    assert len(reports) == 1
    text = reports[0].read_text(encoding="utf-8")
    assert "## pytest split" in text
    assert "unit_suite" in text
