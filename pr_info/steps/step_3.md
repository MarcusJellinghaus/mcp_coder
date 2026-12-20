# Step 3: Contract test for `CommandToolkit`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Add the contract test; no production code changes. Run the project's checks, then the full
unit suite once; one commit for the whole step.

## Precondition

Steps 1 and 2 are done (`mcp_coder.utils.toolkit_contract` and
`tests/toolkits/command/conftest.py` exist). If the test fails because `CommandToolkit`
itself breaks a contract rule (not because of the sample), write one line to
`pr_info/.blocked.txt` naming the reported problem and stop.

## WHERE

- Create `tests/toolkits/command/test_toolkit_contract.py`

## WHAT

```python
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
```

## HOW

- No pytest marker: unit tier by user decision (named exception to #1949), like the
  unmarked `fake_npm` tests in `test_toolkit_run.py`.
- `fake_npm` puts `fakenpm` on PATH and returns `tmp_path/scripts`; `tmp_path` is the
  project dir, the run writes only `tmp_path/out/junit.xml`.
- Construct `CommandToolkit(SAMPLE)` directly — never via `load_toolkit()` (the autouse
  `_resolvable_formatter` fixture would substitute `PythonToolkit`).
- Default `failing_request="test@quick"`.
- Comment above `SAMPLE` (one or two lines): built in `tmp_path`, not checked in, because
  runs rewrite the JUnit report inside the project dir.

## ALGORITHM

```
write scripts/pass.py   -> exit 0
write scripts/test.py   -> write out/junit.xml (1 pass, 1 fail), exit 1
check_toolkit runs test@quick twice -> findings, key "pkg.TestA::test_fail" both times
check_toolkit checks describe / verify / prompt_fragments shapes
assert no problems
```

## DATA

`check_toolkit(...)` returns `list[str]`; expected `[]`. On failure pytest shows the list
of broken rules.
