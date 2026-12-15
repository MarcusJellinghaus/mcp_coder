# Step 1 — Public rebase interface, in place

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) only. Tests first, then the code. Do not move any
> module yet. One commit.

## Goal

Callers stop importing private rebase names. Still in the old module
`workflow_steps/rebase.py`: two renames and one new helper.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py` — renames + new helper
- Callers: `workflows/implement/core.py`, `workflows/create_pr/pre_creation.py`,
  `workflows/create_pr/post_creation.py`, `workflow_steps/merge.py`,
  `workflows/fix_conflict/core.py`, `cli/commands/merge_pr.py`,
  `workflows/rebase_automated.py`
- New test file: `tests/workflow_steps/test_rebase_or_reset.py`
- Tests that patch / import the renamed names (see the list in HOW)
- `docs/hub/data-inventory/pr.md` (`_poll_mergeable_state` → `poll_mergeable_state`)

## WHAT

- Rename (use `rename_symbol`, then fix the patch strings it does not rewrite):
  - `_attempt_rebase_and_push` → `attempt_rebase_and_push`
  - `_poll_mergeable_state` → `poll_mergeable_state`
- New function in `workflow_steps/rebase.py`, placed after `_reset_hard`:

```python
def rebase_and_push_or_reset(
    project_dir: Path,
    branch: str | None,
    prefix: str,
    *,
    suffix: str = "",
    warn: bool = True,
) -> RebaseOutcome:
    """Git-only rebase and push; log a not-ok outcome, then undo an unpushed rebase.

    Resets to the HEAD read before the rebase (not the rebase's internal
    pre-rebase SHA: a renormalize commit can sit between them). The outcome
    line is logged before the reset.
    """
```

## ALGORITHM

```
head_before = get_latest_commit_sha(project_dir)
outcome = attempt_rebase_and_push(project_dir)
if not outcome.ok:
    level = WARNING if warn and outcome.reason in WARN_REASONS else OUTPUT
    logger.log(level, "%s%s", rebase_outcome_line(outcome, branch, prefix), suffix)
if outcome.reason == "push_failed" and head_before: _reset_hard(project_dir, head_before)
return outcome
```

`OUTPUT` comes from `mcp_coder.utils.log_utils`.

## HOW (callers)

- `create_pr/pre_creation.py` `_rebase_if_needed`: replace the `head_before` read,
  the rebase call, the log and the reset with
  `rebase_and_push_or_reset(project_dir, branch, "Before PR creation: ", suffix="; continuing without rebase")`.
  Drop the now unused imports (`_reset_hard`, `WARN_REASONS`, `rebase_outcome_line`,
  `get_latest_commit_sha` if unused).
- `create_pr/post_creation.py` `_check_mergeability_and_ci`: same with prefix
  `"After PR creation: "` and the same suffix. Its `head_before` parameter becomes
  unused: remove it and the argument at its call site (`run_post_creation` keeps its
  own `head_before` for the refresh check).
- `workflow_steps/merge.py` (the `dirty` / `behind` branch): replace
  `before = …`, the rebase call, the OUTPUT log and the reset with
  `rebase = rebase_and_push_or_reset(target, branch, "Auto-merge: ", warn=False)`;
  keep `if rebase.reason == "conflict": return …` and `if not rebase.ok: return _failed(result, state, rebase)`.
  `target` is a `Path` at that point (checked just above).
- `implement/core.py`, `rebase_automated.py`: rename only (`implement` must not use the helper).
- `fix_conflict/core.py`, `merge_pr.py`, `merge.py`, `post_creation.py`: `poll_mergeable_state`.
- Comments / docstrings naming the old names (e.g. `review/handoff.py`): replace the names only.

## Tests (write first)

`tests/workflow_steps/test_rebase_or_reset.py`, patching
`mcp_coder.workflow_steps.rebase.{get_latest_commit_sha,attempt_rebase_and_push,_reset_hard}`:

- ok outcome → no log line, no reset, outcome returned;
- `push_failed` → line logged, then `_reset_hard(project_dir, <HEAD read before>)`
  (assert order with a parent `MagicMock`);
- `push_failed` with HEAD `None` → no reset;
- `conflict` / `rebase_failed` → line logged at OUTPUT, no reset;
- a `WARN_REASONS` reason logs WARNING with `warn=True`, OUTPUT with `warn=False`;
- message equals `rebase_outcome_line(outcome, branch, prefix) + suffix`.

Then update existing tests:

- Patch strings `<caller>._attempt_rebase_and_push` / `<caller>._poll_mergeable_state`
  → public names (implement, create_pr, fix_conflict, review, merge, merge_pr,
  `test_phase_lines_rebase_merge.py`, `tests/workflow_utils/test_phase_lines_shared.py`,
  `tests/workflows/rebase/test_rebase_automated.py`, `tests/workflow_steps/test_rebase*.py`).
- create_pr and merge tests that mocked the rebase at the caller now mock
  `<caller>.rebase_and_push_or_reset` (return the outcome; simulate any HEAD change
  in its side effect). Tests that assert the outcome line text or the reset
  (e.g. `create_pr/test_output_lines.py`, the reset test in
  `create_pr/test_post_creation.py`, `test_merge*.py`) instead patch
  `mcp_coder.workflow_steps.rebase.attempt_rebase_and_push`,
  `…rebase.get_latest_commit_sha` and `…rebase._reset_hard` so the real helper runs.
  `caplog` filters on the caller's logger name move to `mcp_coder.workflow_steps.rebase`.
- `tests/workflows/create_pr/test_output_lines.py` `TestPhaseBCiLines._run` (about line 364)
  calls `_check_mergeability_and_ci` directly: drop the positional `head_before`
  argument (`_SHA`). Its conflict test (`test_post_conflict_outcome_line`) stops
  patching `_POST._attempt_rebase_and_push`; it patches
  `mcp_coder.workflow_steps.rebase.attempt_rebase_and_push` (plus
  `…rebase.get_latest_commit_sha`) so the real helper logs the asserted line.
- Keep every assertion on line text, level, order and reset SHA.

## DATA

`rebase_and_push_or_reset` returns the `RebaseOutcome` of `attempt_rebase_and_push`
unchanged. No new types.

## Done

No production module outside `workflow_steps/rebase.py` imports `_attempt_rebase_and_push`,
`_poll_mergeable_state` or `_reset_hard` (`workflows/rebase.py` still imports
`_reset_hard` / `_check_branch_not_moved`; it moves into the package in step 3).
The new test file is moved and renamed to
`tests/workflow_steps/rebase/test_git_only_or_reset.py` in step 2.
All checks pass.
