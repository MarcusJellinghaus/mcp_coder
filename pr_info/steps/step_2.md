# Step 2 — Bookkeeping commit messages

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the implementation. Run pylint, mypy and the fast
> unit tests (see CLAUDE.md); all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/create_plan/core.py` (plan commit, ~line 673)
- `src/mcp_coder/workflows/implement/task_tracker_prep.py` (`commit_paths` call, ~line 148)
- `src/mcp_coder/workflows/create_pr/core.py` (`_cleanup_commit_push`, ~line 464)
- Tests: `tests/workflows/create_plan/test_main.py`,
  `tests/workflows/implement/test_task_tracker_prep.py`,
  `tests/workflows/create_pr/test_workflow_helpers.py`

## WHAT

Change the hardcoded strings in place (no new constants, no new functions):

| File | Old | New |
|---|---|---|
| `create_plan/core.py` | `f"Initial plan generated for issue #{issue_number}"` | `f"Plan creation: add plan for issue #{issue_number}"` |
| `task_tracker_prep.py` | `"TASK_TRACKER.md with implementation steps and PR tasks updated"` | `"Implement: add steps to task tracker"` |
| `create_pr/core.py` | `"chore: clean up build artifacts"` | `"PR creation: remove pr_info/"` |

## HOW

- The tracker message is the same for populate and repair paths.
- `_cleanup_commit_push` docstring keeps describing the cleanup; profiler
  output is gitignored and never committed, so the message is accurate.

## ALGORITHM

None (string changes).

## DATA

Unchanged call shapes: `commit_all_changes(message, project_dir)`,
`commit_paths(message, paths, project_dir)`.

## Tests

- `test_main.py` line ~226: expect `"Plan creation: add plan for issue #123"`.
- `test_task_tracker_prep.py`: in a test where the LLM populates the tracker
  and the commit runs, assert
  `mocks.commit.call_args.args[0] == "Implement: add steps to task tracker"`.
  The repair path commits through the same call, so one test covers both.
- `test_workflow_helpers.py` `test_success_returns_none`: replace
  `mock_commit.assert_called_once()` with
  `mock_commit.assert_called_once_with("PR creation: remove pr_info/", Path("/test"))`.
