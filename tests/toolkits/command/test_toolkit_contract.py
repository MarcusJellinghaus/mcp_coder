"""`CommandToolkit` conforms to the upstream toolkit contract."""

from pathlib import Path
from typing import Any

from mcp_coder.toolkits.command import CommandToolkit
from mcp_coder.utils.toolkit_contract import check_toolkit

from .conftest import _exit_script, _writes_report

_JUNIT_ONE_FAILED = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="s" tests="2">
  <testcase classname="pkg.TestA" name="test_ok"/>
  <testcase classname="pkg.TestA" name="test_fail">
    <failure message="expected 1, got 2">trace</failure>
  </testcase>
</testsuite></testsuites>
"""

# The sample project is built in tmp_path, not checked in: each run rewrites
# the JUnit report inside the project dir.
SAMPLE: dict[str, Any] = {
    "test": {
        "quick": [
            {"argv": ["fakenpm", "pass"], "timeout": 30},
            {
                "argv": ["fakenpm", "test"],
                "parser": "junit",
                "report": "out/junit.xml",
                "timeout": 30,
            },
        ]
    }
}


def test_command_toolkit_meets_contract(fake_npm: Path, tmp_path: Path) -> None:
    """The sample's test@quick reports findings and every contract rule holds."""
    _exit_script(fake_npm, "pass", 0)
    _writes_report(fake_npm, _JUNIT_ONE_FAILED, 1)
    assert check_toolkit(CommandToolkit(SAMPLE), tmp_path) == []
