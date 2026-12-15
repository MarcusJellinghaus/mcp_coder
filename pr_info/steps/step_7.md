# Step 7 — Docs and final wrap-up

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Documentation only, plus the final full check run. One commit.

## WHERE

- `docs/architecture/workflows.md`
- `docs/architecture/architecture.md`
- `docs/hub/data-inventory/issue.md`, `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/repo.md`
- `docs/repository-setup/github.md`

## WHAT / HOW

`docs/architecture/workflows.md`:
- Purpose: `create_plan`, `review`, `implement`, `fix_ci`, `fix_conflict` and `create_pr` are
  built this way (drop "the other workflows still report their own failures (see Known gaps)").
- Remove the section "Known gaps for the other workflows" (all five lines are closed).
- "Later extensions": keep only what is still open ("Entry-point steps never raise
  `WorkflowAbort`" moves into the `WorkflowAbort` rules if not already there); remove the
  section if empty.
- Mention create_pr's two runtime calls (`PHASE_A` / `PHASE_B` via `dataclasses.replace`,
  handover through `run_workflow_result`) in the Runtime contract.

`docs/architecture/architecture.md`: the shared auto-merge is `workflow_steps/merge.py`
(merge helpers) plus `workflow_steps/merge_finish.py` (`finish_auto_merge`,
`auto_merge_after_fix` step for `fix_ci` / `fix_conflict`).

Hub data inventory (check every reference against the current code; update paths and line
numbers):
- `issue.md`: `create_pr/core.py:182` (assignee username) → `create_pr/pr_ops.py`.
- `repo.md`: `create_pr/core.py:178` → `create_pr/pr_ops.py`.
- `pr.md`: `auto_merge_pending` row → create-pr `post_creation.py` (`auto_merge_verified`),
  fix-ci / fix-conflict `workflow_steps/merge_finish.py` (`auto_merge_after_fix`);
  `resolve_auto_merge` location (`cli/utils.py`, current line); `poll_mergeable_state` →
  `workflow_steps/rebase/git_only.py`; other `merge.py:<line>` references to their current lines.

`docs/repository-setup/github.md`: PR creation and the best-effort assignee are in
`workflows/create_pr/pr_ops.py`.

## ALGORITHM

```
for each doc above: search for fix_ci/core.py, fix_conflict/core.py, create_pr/core.py,
    handle_create_pr_failure, merge.py:<n>, cli/utils.py:<n>; point to the current location
confirm the issue's "Done when" criteria (below)
```

## DATA

None.

## Final checks

- `run_create_pr_workflow` and every new function at C901 ≤ 15 (no new `noqa: C901`).
- `workflow_scripts` lists `fix_ci.core`, `fix_conflict.core`, `create_pr.core`.
- No reference to `handle_create_pr_failure`, `_handle_create_pr_failure` or a `_fail`
  helper remains under `src/` or `tests/`.
