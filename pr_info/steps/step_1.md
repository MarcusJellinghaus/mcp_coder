# Step 1 — Split `tests/jenkins_tools/test_watch_epic_mode.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move: move whole top-level statements by hand and change nothing inside them.
> The only other edits are the new file's docstring and imports.
> Finish with format, ruff, mypy and the targeted pytest run, then make one commit with the two files.

## WHERE

- Create: `tests/jenkins_tools/test_watch_epic_mode_candidates.py`
- Modify: `tests/jenkins_tools/test_watch_epic_mode.py`

## WHAT (moved unchanged, in this order)

The block runs from `def pattern_client(` to the end of `test_watch_epic_mode.py` (currently lines 375–707):

- helpers:
  - `pattern_client(builds: list[BuildInfo]) -> MagicMock`
  - `labels_of(out: str) -> list[str]`
  - `held_back() -> list[dict[str, Any]]` (stays in place, between the tests)
- tests, from `test_repos_are_read_before_the_first_listing` to `test_a_status_change_of_a_left_candidates_build_does_not_rejoin_it`, with their `@pytest.mark.parametrize` decorators.

Stays in `test_watch_epic_mode.py`:

- every name above `pattern_client`, including `JOB_BUILDS`;
- the event tests from `test_your_turn_is_an_event_once_and_the_watch_goes_on` to `test_jenkins_error_still_ends_the_epic_watch`.

## HOW

Header of the new file (the formatter may reorder the imports):

```python
"""Epic-mode watch tests: candidates joining and leaving, rebuild, done, --since."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import BuildInfo, JenkinsClient
from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools.watch_issues import Entry
from tests.jenkins_tools.test_watch import client_listing, growing_log
from tests.jenkins_tools.test_watch_epic_mode import (
    EPIC,
    HUMAN,
    IMPL,
    cache,
    lines_with,
    raw,
    refs,
    run_epic,
    sub,
)
from tests.jenkins_tools.test_watch_list import list_clock
```

- After the cut, `test_watch_epic_mode.py` still uses all of its imports. Do not edit its import block.
- The file must end right after `test_jenkins_error_still_ends_the_epic_watch` (a single trailing newline).
- `jenkins_watch` is needed for `monkeypatch.setattr(jenkins_watch, "found_names", ...)`. That target is a source module, so it stays valid.

## ALGORITHM

```
n_before = collect-only count of test_watch_epic_mode.py
save new file = header + text of lines [def pattern_client .. EOF] copied exactly
cut those lines (and the blank lines above them) from test_watch_epic_mode.py
format; ruff; mypy
n_after = collect-only count of both files; assert n_after == n_before
run the unit tests of tests/jenkins_tools/; commit the two files
```

## DATA

- Expected `--collect-only` items (counted by hand; the binding check is before == after):
  - before: 32;
  - after: 10 in `test_watch_epic_mode.py` + 22 in `test_watch_epic_mode_candidates.py`.
- Expected size: about 372 lines and about 360 lines, both below 650.

## Checks

1. `mcp__mcp-tools-py__run_pytest_check(extra_args=["--collect-only", "-q", "tests/jenkins_tools/test_watch_epic_mode.py"])` — run this **before** editing and record the count.
2. `mcp__mcp-tools-py__run_format_code`
3. `mcp__mcp-tools-py__run_ruff_check`
4. `mcp__mcp-tools-py__run_mypy_check`
5. `--collect-only -q` on both files; the total must equal the count from check 1.
6. `mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter from summary.md>], extra_args=["tests/jenkins_tools"])`
   - This also covers `test_watch_epic_polls.py`, which imports helpers from `test_watch_epic_mode`.

## Preconditions and blockers

- If `def pattern_client(` is missing, or the block from it to the end of the file holds anything other than the helpers and tests listed under WHAT: write one line to `pr_info/.blocked.txt` and stop.
- If the collect count differs, or a test fails, and only import edits or whole-statement moves can't fix it: write one line to `pr_info/.blocked.txt` and stop.

## Commit

Use `git_commit` with `paths=["tests/jenkins_tools/test_watch_epic_mode.py", "tests/jenkins_tools/test_watch_epic_mode_candidates.py"]` and this message:

```
refactor(tests): split test_watch_epic_mode.py into event and candidate tests
```
