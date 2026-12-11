# Summary — #1753 Git-only rebase outcome lines: plain words and a caller-chosen level; merge failure report

## Goal

The git-only rebase (`_attempt_rebase_and_push`, `src/mcp_coder/workflow_steps/rebase.py`) runs without an
LLM fallback in implement, create_pr (pre- and post-creation) and merge. Today these callers print the raw
internal value (`Rebase result: conflict`, `Auto-merge: rebase hit a conflict`), and the step itself logs
WARNINGs for expected paths. After this change:

- each caller prints **one plain-words outcome line** for a non-ok outcome, at a **level it chooses**
  (no line for `ok`);
- the step logs `dirty_tree`, `base_missing` and push failure at **INFO** (the caller picks the level);
- merge's two exit-1 outcomes (`pr_merge_conflict`, `merge_failed`) log **exactly one failure banner**
  from `finish_auto_merge`, before the label write;
- merge's and fix-conflict's issue comments, and review's `Rebase gate did not pass (…)` WARNING, show
  **plain words** instead of raw reason values.

## Architectural / design changes

1. **One plain-words source for rebase outcomes, in `workflow_steps/rebase.py`.**
   `_PLAIN_REASONS` / `_plain_reason` move down from `workflows/fix_conflict/core.py` as public
   `PLAIN_REASONS` / `plain_reason` (unchanged behaviour, still appends `llm_detail`; `branch` may now be
   `None` → literal `<branch>`). The map lives in `workflow_steps` because merge (also in
   `workflow_steps`) can't import `workflows`. Two small builders read the same map:
   - `rebase_outcome_line(outcome, branch, prefix)` — the outcome fragment for log lines: plain reason,
     the likely conflicting files for `conflict`, the next step for `push_failed`, and
     `- aborted, branch unchanged` only when `RebaseOutcome.branch_unchanged` is True. It replaces
     #1752's `_stop_line` (`workflows/rebase_automated.py`), which is deleted; its single call site
     calls `rebase_outcome_line(outcome, None, "Git-only ")` (output byte-identical).
   - `comment_reason(outcome)` — the `Reason` field of an issue comment: `BRANCH_MOVED_REASON` for
     `branch_moved`, otherwise the map text without `llm_detail` and without files (comments carry
     separate `LLM rebase` / `Likely conflicting files` fields). Used by merge and fix-conflict.
   - `WARN_REASONS` — `frozenset({"dirty_tree", "base_missing", "branch_moved", "push_failed"})`, the D3
     WARNING column shared by implement and create_pr (both "continue without rebase"). merge logs
     every outcome line at OUTPUT.
   - One map entry changes: `rebase_failed` → `"rebase failed"` (was `"git rebase failed"`) so that
     `"Git-only " + text` reads right. Intended output change for fix-conflict (WorkflowFailure message,
     end line, `ok … (…)` WARNING); no test pins the old text.
2. **Caller-chosen level (log-level rule 1 of `docs/architecture/logging.md`).** The step only returns
   the outcome; implement / create_pr / merge decide OUTPUT vs WARNING. Prefixes never start with
   `Implement: ` or `PR creation: ` (they would count as section starts in `tests/section_pattern.py`):
   `Before implementing: `, `Before PR creation: `, `After PR creation: `, `Auto-merge: `.
3. **Banner-only failure report.** `log_failure_banner(failure)` is split out of
   `handle_workflow_failure` (`workflow_utils/failure_handling.py`); both `handle_workflow_failure` and
   `finish_auto_merge` use it. The banner lives in `finish_auto_merge` (only the three workflows call it),
   not `finish_merge_outcome` (also called by the hub).
4. **Review keeps its own map.** `_REBASE_HANDOFF` (`workflows/review/handoff.py`, unchanged) supplies the
   reason text for review's WARNING so one review run shows one wording.

No new modules in `src/`; no new dependencies; no import-layer changes (`workflow_steps` already imports
`workflow_utils.failure_handling`; `workflows` already imports `workflow_steps.rebase`; `review/steps.py`
importing `review/handoff.py` creates no cycle).

## Example lines

| Caller | Outcome | Level | Line |
|---|---|---|---|
| implement | conflict, abort verified | OUTPUT | `Before implementing: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged; continuing without rebase` |
| implement | dirty_tree | WARNING | `Before implementing: uncommitted changes in the working tree; continuing without rebase` |
| implement | push_failed | WARNING | `Before implementing: push failed - check origin/<branch> before re-running; continuing` |
| create_pr pre | conflict | OUTPUT | `Before PR creation: rebase stopped on conflicts (likely in 1 file(s): a.py); continuing without rebase` |
| create_pr post | branch_moved | WARNING | `After PR creation: origin/5-feat has commits this checkout does not have; continuing without rebase` |
| merge | conflict | OUTPUT | `Auto-merge: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)` |
| rebase_automated | conflict | OUTPUT | `Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)` (unchanged) |

implement's `push_failed` tail is `; continuing` (not `without rebase`): implement does not reset after a
failed push, so its local branch is rebased but unpushed. create_pr resets on `push_failed`, so
"continuing without rebase" is true there.

## Files

Created:
- `pr_info/steps/summary.md`, `pr_info/steps/step_1.md` … `step_8.md`
- `tests/workflow_steps/test_rebase_outcome_text.py` (helper tests; `tests/workflow_steps/test_rebase.py`
  is 722 lines, limit 750)

Modified (src):
- `src/mcp_coder/workflow_steps/rebase.py` — helpers (step 1), D1 INFO levels (step 5)
- `src/mcp_coder/workflows/rebase_automated.py` — `_stop_line` deleted, call site uses `rebase_outcome_line` (step 1)
- `src/mcp_coder/workflows/fix_conflict/core.py` — import moved helpers (step 1), `_fail` Reason (step 7)
- `src/mcp_coder/workflows/implement/core.py` — outcome line (step 2)
- `src/mcp_coder/workflows/create_pr/pre_creation.py`, `post_creation.py` — outcome lines (step 3)
- `src/mcp_coder/workflow_steps/merge.py` — outcome line, comment fields (step 4)
- `src/mcp_coder/workflow_utils/failure_handling.py` — `log_failure_banner` (step 6)
- `src/mcp_coder/workflow_steps/merge_finish.py` — banner in `finish_auto_merge` (step 6)
- `src/mcp_coder/workflows/review/steps.py` — WARNING wording (step 8)

Modified (tests):
- `tests/workflows/fix_conflict/test_output_lines.py`, `tests/workflows/rebase/test_rebase_automated.py` (step 1), `tests/workflows/fix_conflict/test_core.py` (step 7)
- `tests/workflows/implement/test_output_lines.py`, `tests/workflows/implement/test_core_workflow.py` (step 2)
- `tests/workflows/create_pr/test_output_lines.py` (step 3)
- `tests/workflow_steps/test_merge.py` (step 4)
- `tests/workflow_steps/test_rebase.py` (step 5)
- `tests/workflow_utils/test_failure_handling.py`, `tests/workflow_steps/test_merge_finish.py` (step 6)
- `tests/workflows/review/test_steps.py` (step 8)

Not changed: `workflows/review/handoff.py` (`_REBASE_HANDOFF`), `_check_branch_not_moved`,
`finish_merge_outcome`, `_failed`'s `WARNING: Auto-merge failed: …`, `tests/jenkins_operations/test_console_log.py`
(its `Rebase result: ok` is parser sample input, not output of changed code).

## Checks (every step)

Per `.claude/CLAUDE.md`: `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`, and
`mcp__mcp-tools-py__run_pytest_check` with the unit filter and the step's test files as relative paths:

```
markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"]
```

Run `mcp__mcp-tools-py__run_format_code` before the commit. One commit per step.
