# Step 1: Rename `review/steps.py` to `review/after_steps.py` (pure move)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`. This step is a pure move with no behaviour change: rename the review helper module and update every import and patch target. Produce one commit.

## Precondition

#1890 must be merged into this branch: `src/mcp_coder/workflow_steps/rebase/__init__.py` exists and `src/mcp_coder/workflows/rebase_automated.py` does not.
- If not, write one line to `pr_info/.blocked.txt` (`#1890 not merged: workflow_steps/rebase/ package missing`) and stop.

## WHERE

- Move `src/mcp_coder/workflows/review/steps.py` → `src/mcp_coder/workflows/review/after_steps.py` (use `move_file`, so git history is kept).
- Move `tests/workflows/review/test_steps.py` → `tests/workflows/review/test_after_steps.py`.
- Update the importers:
  - `src/mcp_coder/workflows/review/core.py`: `from .after_steps import _after_steps, _resolve_context, round_applied`.
  - `tests/workflows/review/conftest.py`: the `steps` import and its five patch targets (`get_current_branch_name`, `get_latest_commit_sha`, `detect_base_branch`, `rebase_with_llm_fallback`, `check_and_fix_ci`) now target `after_steps`.
  - `tests/workflows/review/test_after_steps.py`, `test_after_steps_llm_rebase.py`, `test_output_lines.py`, `test_phase_lines.py`, `test_round_applied.py`, `test_core_flush_ci.py`, `test_core_failure_detail.py`: patches, direct calls and `steps.__name__` logger assertions all become `after_steps`.
  - Find any remaining reference with a search for `review.steps`, `import steps` and `steps\.` under `tests/workflows/review/` and `src/mcp_coder/workflows/review/`.

## WHAT

No new functions. The functions `_resolve_context`, `_after_steps` and `round_applied` keep their names and signatures.

## HOW

- Update the module docstring of `after_steps.py`. Drop "They live outside `core` to keep that module under its line budget"; the module simply holds the review's technical helpers: context resolution, after-steps and `round_applied`.
- Comments and docstrings that mention `steps._after_steps` now say `after_steps._after_steps`.
- In `test_after_steps.py`, rename the module alias to `after_steps` and update its module docstring.

## ALGORITHM

None (pure move).

## DATA

Unchanged.

## Tests

No new tests. All existing review tests must pass against the new module path.
