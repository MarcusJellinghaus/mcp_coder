# Step 2 — Split `tests/jenkins_tools/test_watch_list.py`, then the final checks

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> This is a pure move: move whole top-level statements by hand and change nothing inside them.
> The only other edits are:
> - the new file's docstring and imports;
> - removing the now-unused `watch_cli` import from `test_watch_list.py`;
> - dropping the `# --- main() with --issues ---` comment.
>
> Run the step checks, then the final checks, then make one commit with the two files.

## WHERE

- Create: `tests/jenkins_tools/test_watch_cli_issues.py`
- Modify: `tests/jenkins_tools/test_watch_list.py`

## WHAT (moved unchanged, in this order)

The block runs from `NOTE = ` to the end of `test_watch_list.py` (currently lines 548–671):

- `NOTE: str`
- `class FakeSetup` — `__init__(self, error: str | None = None)` and `__call__(self, text, repo, job, cwd) -> tuple[Any, list[str]]`
- `fake_main(monkeypatch, result="idle") -> tuple[FakeSetup, list[tuple[Any, Any]], MagicMock]`
- the seven tests, with their decorators:
  - `test_issues_with_issue_list_or_inspect_exits_2`
  - `test_repo_with_issues_is_passed_to_setup_issues`
  - `test_setup_issues_error_exits_2_before_the_client`
  - `test_since_help_mentions_issues`
  - `test_issues_with_since_runs_the_list_watch`
  - `test_notes_are_printed_before_the_watch_and_copied_to_output`
  - `test_jenkins_error_with_issues_exits_3`

Drop the comment `# --- main() with --issues ---` (currently line 546); the new file's docstring says the same thing.

Stays in `test_watch_list.py`: everything up to and including `test_start_check_judges_each_entrys_newest_build`.

## HOW

Header of the new file (the formatter may reorder the imports):

```python
"""Unit tests for watch_cli.main() with --issues (setup, watch and client faked)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_tools import watch as jenkins_watch
from mcp_coder.jenkins_tools import watch_cli, watch_issues
from mcp_coder.jenkins_tools.watch_issues import Entry, WatchList
from tests.jenkins_tools.test_watch_list import A_NAME
```

- Import `Entry` and `WatchList` from the source module, not the module-level aliases in `test_watch_list.py`.
- `watch_issues` (the module) is needed for `watch_issues.combined_pattern(...)`.
- In `test_watch_list.py`, change
  `from mcp_coder.jenkins_tools import watch_cli, watch_issues, watch_labels, watch_output`
  to
  `from mcp_coder.jenkins_tools import watch_issues, watch_labels, watch_output`.
  Its other imports (`MagicMock`, `Path`, `Any`, `pytest`, `jenkins_watch`) are still used. Leave them.
- `test_watch_list.py` must end right after `test_start_check_judges_each_entrys_newest_build` (a single trailing newline).
- The moved `monkeypatch.setattr(watch_cli, ...)` targets are source modules, so they stay valid.

## ALGORITHM

```
n_before = collect-only count of test_watch_list.py
save new file = header + text of lines [NOTE = .. EOF] copied exactly
cut the section comment + those lines (and the blank lines above) from test_watch_list.py
drop watch_cli from test_watch_list.py's import line; format; ruff; mypy
n_after = collect-only count of both files; assert n_after == n_before
run the unit tests of tests/jenkins_tools/, then the final checks; commit the two files
```

## DATA

- Expected `--collect-only` items (counted by hand; the binding check is before == after):
  - before: 33;
  - after: 24 in `test_watch_list.py` + 9 in `test_watch_cli_issues.py`.
- Expected size: about 544 lines and about 140 lines, both below 650.

## Step checks

1. `mcp__mcp-tools-py__run_pytest_check(extra_args=["--collect-only", "-q", "tests/jenkins_tools/test_watch_list.py"])` — run this **before** editing and record the count.
2. `mcp__mcp-tools-py__run_format_code`
3. `mcp__mcp-tools-py__run_ruff_check`
4. `mcp__mcp-tools-py__run_mypy_check`
5. `--collect-only -q` on both files; the total must equal the count from check 1.
6. `mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter from summary.md>], extra_args=["tests/jenkins_tools"])`
   - This also covers `test_watch_prs.py`, `test_watch_epic_mode.py`, `test_watch_epic_mode_candidates.py` and `test_watch_epic_polls.py`, which import from `test_watch_list`.

## Final checks (whole PR)

1. Full unit suite: `mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter from summary.md>])`
2. `mcp__mcp-tools-py__run_pylint_check`, `run_vulture_check`, `run_lint_imports_check` and `run_tach_check`
3. `mcp__mcp-workspace__check_file_size(max_lines=650)` must not list any of the four files:
   - `test_watch_epic_mode.py`
   - `test_watch_epic_mode_candidates.py`
   - `test_watch_list.py`
   - `test_watch_cli_issues.py`

   Other files, including `src/mcp_coder/jenkins_tools/watch.py`, are still listed. That is expected.
4. `mcp__mcp-workspace__git(command="diff", args=["main...HEAD"])` (compact) plus the uncommitted changes. Only moved blocks, the new files' headers, the `watch_cli` import removal and the dropped section comment may remain.
5. `src/mcp_coder/jenkins_tools/watch.py` does not appear in the diff.

## Preconditions and blockers

- If `NOTE = ` or `class FakeSetup` is missing, or the block from them to the end of the file holds anything other than the names listed under WHAT: write one line to `pr_info/.blocked.txt` and stop.
- If the collect count differs, or a check fails, and only import edits or whole-statement moves can't fix it: write one line to `pr_info/.blocked.txt` and stop.

## Commit

Use `git_commit` with `paths=["tests/jenkins_tools/test_watch_list.py", "tests/jenkins_tools/test_watch_cli_issues.py"]` and this message:

```
refactor(tests): move watch_cli --issues tests out of test_watch_list.py
```
