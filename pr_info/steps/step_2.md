# Step 2 — Split `tests/workflows/review/test_core_after_steps.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> This is a pure move of tests: change nothing inside moved statements. Follow
> `.claude/knowledge_base/refactoring_principles.md`. Step 1 is already committed.
> Produce exactly one commit.

## Goal

`test_core_after_steps.py` (667 lines) → `test_core_after_steps.py` (~500)
+ `test_core_pr_feedback.py` (~185) + one test appended to `test_steps.py`.
Do not touch `conftest.py`, the step-1 files or any `src/` file.

## WHERE

- Create `tests/workflows/review/test_core_pr_feedback.py`
- Modify `tests/workflows/review/test_core_after_steps.py`
- Modify `tests/workflows/review/test_steps.py`

## WHAT — what moves where

### `test_core_pr_feedback.py` ← `test_core_after_steps.py`

With `move_symbol` (8 tests):
`test_impl_lane_threads_pr_feedback_into_both_targets`,
`test_impl_lane_embedded_fence_stays_inside_the_quote_block`,
`test_impl_lane_clean_feedback_is_threaded_without_asserting_findings`,
`test_impl_lane_no_open_feedback_threads_nothing`,
`test_impl_lane_fetches_status_fresh_each_round`,
`test_undeterminable_feedback_logs_warning`,
`test_unknown_ci_status_logs_undeterminable_warning`,
`test_clean_feedback_logs_no_warning`.

By hand, unchanged:
- the section header `# --- Step 3: PR-feedback threading (implementation lane) --------------------`
  above the first test;
- the helper `_undeterminable_warnings(caplog: pytest.LogCaptureFixture) -> list[str]`, placed
  directly above `test_undeterminable_feedback_logs_warning` (as in the source).

If `move_symbol` moves `_undeterminable_warnings` along with its users or imports it from
`test_core_after_steps`, end with the helper defined once, in `test_core_pr_feedback.py`, and no
import from a test module.

Module header:

```python
"""Implementation-lane PR-feedback threading of :func:`run_review_workflow`.

Drives the loop against ``REVIEW_IMPLEMENTATION`` with a mocked
``collect_branch_status``: open feedback reaches the fresh reviewer prompt and
the supervisor report, fenced as data; an undeterminable fetch logs a warning.
The ``env`` fixture and the ``_status``/``_resp``/``_reviewer``/``_run`` helpers
live in ``conftest``.
"""

import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from mcp_coder.checks.branch_status import CIStatus
from tests.workflows.review.conftest import (
    _DISMISS,
    _TASKS,
    _resp,
    _reviewer,
    _run,
    _status,
)
```

### `test_steps.py` ← `test_core_after_steps.py` (with `move_symbol`, 1 test)

`test_rebase_slot_has_no_stale_follow_up_markers` — it inspects `steps._after_steps`, not
`core`. Appended at the end of `test_steps.py`. Add `import inspect` to its stdlib imports;
`steps` is already imported there. The `test_steps.py` module docstring stays unchanged.

### Stays in `test_core_after_steps.py` (19 collected items)

Everything else, including `test_pending_ci_note_exempts_round_from_severity_floor`. The module
docstring stays unchanged.

## HOW — imports of `test_core_after_steps.py` after the step

```python
from pathlib import Path
from types import SimpleNamespace

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.review import core
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION, REVIEW_PLAN
from tests.workflows.review.conftest import (
    _DISMISS,
    _REPORT_MEDIUM,
    _TASKS,
    _label_transition,
    _resp,
    _reviewer,
    _run,
)
```

Removed as unused: `inspect`, `logging`, `pytest`, `CIStatus`, `steps`, `_status`.
Let `run_ruff_fix(select=["F401"])` remove them; ruff / mypy report anything missing.

## ALGORITHM

```
1. baseline = collect-only count of tests/workflows/review   (expect test_core_after_steps.py: 28)
2. move_symbol(test_core_after_steps.py, [8 PR-feedback tests], test_core_pr_feedback.py)
   move_symbol(test_core_after_steps.py, [test_rebase_slot_...], test_steps.py)
3. by hand: section header + _undeterminable_warnings into test_core_pr_feedback.py; docstring
4. fix-up imports (conftest helpers, no test-module imports); add `import inspect` to test_steps.py
5. run_ruff_fix(select=["F401"], target_directories=["tests/workflows/review"]); format
6. collect-only count == baseline; all checks pass; commit
```

## DATA

Collected items: `test_core_after_steps.py` 28 before → `test_core_after_steps.py` 19 +
`test_core_pr_feedback.py` 8 + 1 more in `test_steps.py` after. Directory total unchanged.

## Checks (all must pass before the commit)

1. Baseline before any edit:
   `run_pytest_check(extra_args=["--collect-only", "-q", "tests/workflows/review"])` — note the
   total. Repeat after the move; the totals must be equal. If they differ and you cannot find the
   lost test, write one line to `pr_info/.blocked.txt` and stop.
2. `run_format_code`, `run_mypy_check`, `run_ruff_check`.
3. Targeted unit tests (relative paths, unit marker filter from `CLAUDE.md`):
   `tests/workflows/review/test_core_after_steps.py`, `test_core_pr_feedback.py`, `test_steps.py`.
4. Full unit suite once (unit marker filter from `CLAUDE.md`). On failure, fix and re-run only the
   failed tests and the changed modules' tests.
5. `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check` pass
   (the issue's acceptance criteria require them).
6. `check_file_size(max_lines=650)` lists none of: `test_core.py`, `test_core_failures.py`,
   `test_core_severity_floor.py`, `test_core_pr_feedback.py`, `test_core_after_steps.py`,
   `test_steps.py`, `plan_lane_helpers.py` (all in `tests/workflows/review/`).
7. `git diff main -- src/mcp_coder/workflows/review/core.py tests/workflows/review/conftest.py`
   is empty.
8. Compact diff against the base branch (`mcp__mcp-workspace__git` `diff`, compact) shows only
   moved code, imports, new-file docstrings and the helper module.

If `move_symbol` fails or produces output that cannot be fixed up to the result above, move the
whole test functions by hand instead (unchanged). If that is not possible either, write one line
to `pr_info/.blocked.txt` and stop.

## Commit

`git_commit` with `paths` = the three files of this step. Message:
`refactor(review): move PR-feedback tests out of test_core_after_steps.py (#1688)`
