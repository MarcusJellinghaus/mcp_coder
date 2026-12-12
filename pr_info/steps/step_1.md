# Step 1: Split `tests/workflow_steps/test_rebase.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`).
Move whole top-level classes by hand; change nothing inside them. The only allowed extra
edits are imports, module docstrings, and verbatim copies of the 5 autouse fixtures and the
constants `_MODULE`, `_FULL_SHA`, `_probe`. Produce exactly one commit.

## TDD note

Pure test move: no new tests and no production code. The "test" for this step is that the
collected test count is unchanged and the moved tests pass with their fixtures applied.

## Precondition

Re-read `tests/workflow_steps/test_rebase.py`. It must contain, at top level:
`_PREP_FAILED`, `_MODULE`, `_FULL_SHA`, `_probe`, the 5 autouse fixtures
(`mock_check_base_on_origin`, `mock_probe`, `mock_remote_sha`, `mock_rebase_in_progress`,
`mock_branch_check`), and the classes `TestRebaseOutcome`, `TestBaseSha`,
`TestClassifyFailedRebase`, `TestAttemptRebaseOutcomes`, `TestGetRebaseTargetBranch`,
`TestDirtyWorkingTreeGuard`, `TestMissingBaseGuard`, `TestRebaseIntegration`, `TestResetHard`.
`tests/workflow_steps/test_rebase_guards.py` and `tests/workflows/implement/test_core_rebase.py`
must not exist yet. If any of this does not hold, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify: `tests/workflow_steps/test_rebase.py`
- Create: `tests/workflow_steps/test_rebase_guards.py`
- Create: `tests/workflows/implement/test_core_rebase.py`

## WHAT

| Destination | Receives (unchanged) |
|-------------|----------------------|
| `test_rebase.py` (stays, ~415 lines) | header, `_MODULE`, `_FULL_SHA`, `_probe`, 5 fixtures, `TestRebaseOutcome`, `TestBaseSha`, `TestClassifyFailedRebase`, `TestAttemptRebaseOutcomes`, `TestGetRebaseTargetBranch`, `TestResetHard` |
| `test_rebase_guards.py` (~235 lines) | copy of `_MODULE`, `_FULL_SHA`, `_probe`, 5 fixtures; moved `TestDirtyWorkingTreeGuard`, `TestMissingBaseGuard` |
| `implement/test_core_rebase.py` (~245 lines) | moved `_PREP_FAILED`; copy of `_MODULE`, `_FULL_SHA`, `_probe`, 5 fixtures; moved `TestRebaseIntegration` |

Module docstrings for the new files:
- `test_rebase_guards.py`: `"""Tests for the dirty-tree and missing-base guards of _attempt_rebase_and_push."""`
- `test_core_rebase.py`: `"""Tests for the rebase-and-push step inside run_implement_workflow."""`

## HOW

- Both new files: copy the original header verbatim (imports, `_PREP_FAILED` only into
  `test_core_rebase.py`, `_MODULE`, `_FULL_SHA`, `_probe`, the 5 `@pytest.fixture(autouse=True)`
  fixtures), replace only the module docstring.
- `test_core_rebase.py` must **not** import anything from `tests.workflow_steps`
  (import-linter contract `test_module_independence`). It imports `run_implement_workflow`
  from `mcp_coder.workflows.implement.core` and `TrackerPrepError` from
  `mcp_coder.workflows.implement.task_tracker_prep`, as the original does.
- Do not create a conftest for these fixtures.
- In `test_rebase.py`, delete the moved classes and `_PREP_FAILED`.
- Prune unused imports with `mcp__mcp-tools-py__run_ruff_fix(select=["F401"])`, then run
  `mcp__mcp-tools-py__run_format_code`. Expected leftovers: `test_rebase.py` drops
  `run_implement_workflow`, `TrackerPrepError`; `test_rebase_guards.py` keeps only
  `RebaseOutcome`, `_attempt_rebase_and_push` from the rebase module; `test_core_rebase.py`
  drops `logging` and all `mcp_coder.workflow_steps.rebase` imports.

## ALGORITHM

```
baseline = collect-only count of tests/workflow_steps/test_rebase.py   # before any edit
create the two new files from the verbatim header + moved classes
delete moved classes and _PREP_FAILED from test_rebase.py
ruff fix F401 + format
assert collect-only(test_rebase.py) + (test_rebase_guards.py) + (test_core_rebase.py) == baseline
assert each new file defines all 5 autouse fixtures (search "@pytest.fixture(autouse=True)": 5 hits each)
```

## DATA

Expected counts (verify against the baseline, which is authoritative):
`test_rebase.py` 30, `test_rebase_guards.py` 5, `test_core_rebase.py` 5 — total 40.

## Done when

- Collect-only counts match the baseline (`--collect-only -q -n 0`).
- `mcp__mcp-workspace__check_file_size(max_lines=650)` reports none of the three files.
- The project's checks pass (including lint-imports, since this step crosses test packages).
- Compact diff shows only moves, imports, docstrings and the fixture/constant copies.
- One commit, e.g. `test(rebase): split test_rebase.py into guards and implement integration tests`.
