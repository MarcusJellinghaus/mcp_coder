# Step 1 — Split `tests/workflows/review/test_core.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move of tests: change nothing inside moved statements. Follow
> `.claude/knowledge_base/refactoring_principles.md`. Produce exactly one commit.

## Goal

`test_core.py` (694 lines) → `plan_lane_helpers.py` (~60) + `test_core.py` (~350)
+ `test_core_failures.py` (~225) + `test_core_severity_floor.py` (~110).
Do not touch `test_core_after_steps.py`, `conftest.py` or any `src/` file.

## WHERE

- Create `tests/workflows/review/plan_lane_helpers.py` (helper module, not collected by pytest)
- Create `tests/workflows/review/test_core_failures.py`
- Create `tests/workflows/review/test_core_severity_floor.py`
- Modify `tests/workflows/review/test_core.py`

## WHAT — what moves where

### `plan_lane_helpers.py` ← `test_core.py` (by hand, whole statements, lines 32–77)

The `# --- verdict payloads ---` header, then unchanged:
`_DISMISS`, `_TASKS`, `_ESCALATE`, `_GARBAGE`, `_REPORT`, `_REPORT_LOW`, `_REPORT_NO_SEVERITY`,
`_resp(text: str, session_id: str | None = "sup-1") -> dict[str, Any]`,
`_reviewer(text: str = _REPORT, session_id: str | None = "rev-1") -> dict[str, Any]`,
`_run(project_dir: Path, **kwargs: Any) -> int`,
`_label_transition(mock: MagicMock) -> tuple[str, str]`.

Module header:

```python
"""Plan-lane payloads and helpers shared by the ``test_core*`` review tests.

The helpers drive :func:`run_review_workflow` against ``REVIEW_PLAN``. They differ
from the implementation-lane helpers of the same name in ``conftest.py``
(``_resp``/``_reviewer`` signatures, ``_run`` config), so a test module imports
its helpers from one of the two, never both.
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from mcp_coder.workflows.review import core
from mcp_coder.workflows.review.config import REVIEW_PLAN
```

### `test_core_failures.py` ← `test_core.py` (with `move_symbol`, 10 tests)

`test_timeout_maps_to_timeout_label`, `test_mcp_unavailable_maps_to_mcp_label`,
`test_commit_failure_fails_run_and_skips_push`, `test_push_failure_fails_run`,
`test_generic_exception_at_reviewer_fails_general`,
`test_empty_reports_retry_inline_then_fail_general`, `test_empty_then_valid_report_recovers`,
`test_empty_report_retries_pass_retry_index`, `test_body_escape_is_netted_by_guard`,
`test_deliberate_fail_comment_carries_round_verdict_elapsed`.

The section header `# --- Step 5: broadened excepts + empty-report retry + enriched comment ------`
moves by hand to sit directly above `test_generic_exception_at_reviewer_fails_general`.

### `test_core_severity_floor.py` ← `test_core.py` (with `move_symbol`, 4 tests)

`test_low_severity_at_strict_round_downgrades_to_dismiss`,
`test_high_severity_at_strict_round_stays_tasks`,
`test_unparseable_severity_fails_open_stays_tasks`,
`test_low_severity_below_strict_round_stays_tasks`.

The section header `# --- Step 5: severity floor backstop (plan lane) ---------------------------`
moves by hand above the first of these tests.

### Stays in `test_core.py` (16 collected items)

All other tests, including `test_plan_lane_skips_pr_feedback` with its
`# --- Step 3: PR-feedback threading (plan lane skips it) ---` header. The module docstring
stays unchanged.

## HOW — imports per file

- `test_core.py` (after the step):
  ```python
  from pathlib import Path
  from types import SimpleNamespace
  from unittest.mock import MagicMock

  import pytest

  from mcp_coder.workflows.review import core
  from mcp_coder.workflows.review.config import REVIEW_PLAN
  from tests.workflows.review.plan_lane_helpers import (
      _DISMISS, _ESCALATE, _GARBAGE, _TASKS, _label_transition, _resp, _reviewer, _run,
  )
  ```
  The import must be above `@pytest.mark.parametrize("verdict", [_DISMISS, _ESCALATE])`.
- `test_core_failures.py`: `Path`, `SimpleNamespace`, `MagicMock`, `pytest`, `LLMTimeoutError`,
  `McpServersUnavailableError`, `core`, `reviewer`, `REVIEW_PLAN`, and from `plan_lane_helpers`:
  `_DISMISS`, `_TASKS`, `_resp`, `_reviewer`, `_run`.
- `test_core_severity_floor.py`: `Path`, `SimpleNamespace`, `core`, `REVIEW_PLAN`, and from
  `plan_lane_helpers`: `_REPORT`, `_REPORT_LOW`, `_REPORT_NO_SEVERITY`, `_TASKS`,
  `_label_transition`, `_resp`, `_reviewer`, `_run`.
- Absolute imports (`from tests.workflows.review.plan_lane_helpers import ...`), as the
  existing `test_core_*` files import from conftest. No file imports from
  `tests.workflows.review.test_core`.

Module docstrings for the new test files:

- `test_core_failures.py`:
  `"""Plan-lane failure paths of :func:`run_review_workflow` (mocked LLM).\n\nLLM, commit and push failures map to their failure labels; empty reports retry\ninline; the guard nets an escape from ``body()``; deliberate failure comments\ncarry round, verdict and elapsed time.\n"""`
- `test_core_severity_floor.py`:
  `"""Plan-lane severity-floor backstop of :func:`run_review_workflow` (mocked LLM).\n\nFrom the strict round on, a ``tasks`` verdict over a report with only low\nfindings is downgraded to ``dismiss``; high or unparseable severity is not.\n"""`

## ALGORITHM

```
1. baseline = collect-only count of tests/workflows/review      (expect test_core.py: 30)
2. create plan_lane_helpers.py; delete lines 32-77 from test_core.py; import helpers from it
3. move_symbol(test_core.py, [10 failure tests], test_core_failures.py)
   move_symbol(test_core.py, [4 severity tests], test_core_severity_floor.py)
4. fix-up: repoint any test_core import to plan_lane_helpers; undo module-qualified call
   sites; add docstrings; move the two section headers by hand
5. run_ruff_fix(select=["F401"], target_directories=["tests/workflows/review"]); format
6. collect-only count == baseline; checks pass; commit
```

## DATA

Collected items: `test_core.py` 30 before → `test_core.py` 16 + `test_core_failures.py` 10 +
`test_core_severity_floor.py` 4 after. Directory total unchanged.

## Checks (all must pass before the commit)

1. Baseline before any edit:
   `run_pytest_check(extra_args=["--collect-only", "-q", "tests/workflows/review"])` — note the
   total. Repeat after the move; the totals must be equal. If they differ and you cannot find the
   lost test, write one line to `pr_info/.blocked.txt` and stop.
2. `run_format_code`, `run_mypy_check`, `run_ruff_check`.
3. Targeted unit tests (relative paths, unit marker filter from `CLAUDE.md`):
   `tests/workflows/review/test_core.py`, `test_core_failures.py`, `test_core_severity_floor.py`.
4. `check_file_size(max_lines=650)` lists none of the four files of this step.
5. `git diff -- src/mcp_coder/workflows/review/core.py tests/workflows/review/conftest.py` is
   empty.
6. Compact diff (`mcp__mcp-workspace__git` `diff`) shows only moved code, imports, the new
   docstrings and the helper module.

If `move_symbol` fails or produces output that cannot be fixed up to the result above, move the
whole test functions by hand instead (unchanged). If that is not possible either, write one line
to `pr_info/.blocked.txt` and stop.

## Commit

`git_commit` with `paths` = the four files of this step. Message:
`refactor(review): split test_core.py into failures and severity-floor tests (#1688)`
