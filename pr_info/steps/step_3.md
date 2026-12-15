# Step 3 — fix_conflict as a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write/adjust the tests first, then the implementation. Behaviour stays identical except the
> listed deviations (Elapsed line, failure comment after the `merge_verdict` phase, end-line
> duration from `run.start_time`). One commit.

## WHERE

- New: `src/mcp_coder/workflow_steps/notices.py`
- New: `src/mcp_coder/workflows/fix_conflict/definition.py`, `src/mcp_coder/workflows/fix_conflict/steps.py`
- Rewritten: `src/mcp_coder/workflows/fix_conflict/core.py`
- `.importlinter` (add `mcp_coder.workflows.fix_conflict.core` to `workflow_scripts`)
- Tests: new `tests/workflow_steps/test_notices.py`, `tests/workflows/fix_conflict/test_steps.py`;
  re-point `tests/workflows/fix_conflict/test_core.py`, `test_output_lines.py`, `test_phase_lines.py`
- `docs/architecture/workflows.md`, `src/mcp_coder/workflow_utils/runtime.py` docstring (only if step 1 left it incomplete)

## WHAT

`workflow_steps/notices.py` (notice step: posts a comment, the run continues):

```python
def post_branch_moved_notice(
    run: RunContext, *, issue_number: int | None, stage: str, llm_detail: str | None
) -> None
    # no-op unless run.post_issue_comments and issue_number is not None
    # body = build_failure_comment(run.project_dir, title=run.definition.display_name, kind="Failed",
    #     fields=[("Stage", stage), ("Reason", BRANCH_MOVED_REASON),
    #             ("LLM rebase", llm_detail), ("Next step", BRANCH_MOVED_NEXT_STEP)])
    # post_issue_comment(run.project_dir, issue_number, body)
```

(`BRANCH_MOVED_REASON` / `BRANCH_MOVED_NEXT_STEP` from `workflow_steps.rebase`.)

`fix_conflict/definition.py`:

```python
def success_label(_project_dir: Path) -> str: return "pr_created"
def failed_parts(run: RunContext, reason: str) -> CommentParts
    # ([("Stage", None), ("Error", None)], None)
FIX_CONFLICT = WorkflowDefinition(display_name="Fix Conflict",
    busy_label_id="fixing_merge_conflict", failure_labels={"general": "pr_merge_conflict"},
    step_texts={}, success_label_id=success_label, failed_parts=failed_parts,
    crash_label_id="merge_conflict_failed")
```

`fix_conflict/steps.py`:

```python
def rebase_onto_base(run: RunContext) -> RebaseOutcome
    # rebase_with_llm_fallback(run.project_dir, run.provider, run.mcp_config, run.settings_file)
def verdict_for(state: str | None, outcome: RebaseOutcome) -> str | None   # pure
def merge_verdict(run: RunContext, branch: str, outcome: RebaseOutcome) -> tuple[str | None, str | None]
def verdict_abort(verdict: str, outcome: RebaseOutcome, branch: str) -> WorkflowAbort   # not raised
def notify_branch_moved(run: RunContext, branch: str, outcome: RebaseOutcome) -> None
    # post_branch_moved_notice(run, issue_number=extract_issue_number_from_branch(branch),
    #                          stage="Rebase", llm_detail=outcome.llm_detail)
def log_merge_state_unknown(run: RunContext) -> None     # existing OUTPUT note, text unchanged
def log_end_line(run: RunContext, outcome: RebaseOutcome, branch: str) -> None
def _ok_facts(outcome: RebaseOutcome) -> str            # moved unchanged from core.py
```

`fix_conflict/core.py`:

```python
def fix_conflict(run: RunContext) -> int | None            # the script
def run_fix_conflict_workflow(project_dir, provider, mcp_config=None,
                              settings_override=None, auto_merge=False) -> int  # unchanged
```

## HOW

- Entry point: `RunContext(issue_number=None, settings_file=settings_override,
  update_issue_labels=True, post_issue_comments=True, start_time=time.time(),
  definition=FIX_CONFLICT, auto_merge=auto_merge)` → `run_workflow(run, fix_conflict)`.
- Success label from the runtime: `apply_final_label(project_dir, "fixing_merge_conflict", "pr_created")`.
- `current_branch` and `auto_merge_after_fix` from step 2.
- Delete `_fail`, `_post_branch_moved_comment`; `time` / `format_elapsed_time` move to `steps.py`.

## ALGORITHM

Script:

```
branch = current_branch(run); if branch is None: return 1
outcome = rebase_onto_base(run)
state, verdict = merge_verdict(run, branch, outcome)
if verdict: raise verdict_abort(verdict, outcome, branch)
if outcome.reason == "branch_moved": notify_branch_moved(run, branch, outcome)
if state == "unknown": log_merge_state_unknown(run)
log_end_line(run, outcome, branch)
if run.auto_merge: return auto_merge_after_fix(run, branch)
return None
```

`verdict_for`: `dirty` → "still conflicting"; `None` → "no open PR found for branch";
`unknown` and not `outcome.ok` → "mergeable state unknown, rebase did not complete"; else `None`.

`merge_verdict`: `with log_phase("merge_verdict") as phase:` poll → `verdict_for` →
`phase.fail()` on a verdict; return `(state, verdict)`.

`verdict_abort`: `WorkflowAbort("general", "Merge-conflict verdict", verdict if outcome.ok
else f"{verdict} - {plain_reason(outcome, branch)}", fields=...)` with fields Verdict; Reason
(`None` if ok else `comment_reason(outcome)`); Base; "Likely conflicting files" if reason is
`conflict` else "Uncommitted files" (joined files or `None`); LLM rebase; Next step
(`BRANCH_MOVED_NEXT_STEP` only for `branch_moved`).

`log_end_line`: same texts as today; `extra = ", auto-merge next" if run.auto_merge`; total =
`format_elapsed_time(time.time() - run.start_time)`.

## DATA

- Failed comment: Stage / Error removed by `failed_parts`; verdict fields from `abort.fields`;
  Elapsed added by the runtime. Banner: Stage "Merge-conflict verdict", Error from the message.
- Crash → `merge_conflict_failed`, "Fix Conflict Crashed".

## Tests

- `tests/workflow_steps/test_notices.py`: posts with title from the definition and the four
  fields; `llm_detail=None` drops the LLM rebase field; no post when comments are off or the
  issue is `None`.
- `tests/workflows/fix_conflict/test_steps.py`: `verdict_for` table; `merge_verdict` phase
  error on a verdict; `verdict_abort` message and fields for ok / conflict / branch_moved;
  `log_end_line` texts (ok git-only, ok LLM, not ok) with and without auto-merge.
- Re-point existing tests:
  - `core.get_current_branch_name` → `mcp_coder.workflow_steps.branch.get_current_branch_name`;
  - `core.rebase_with_llm_fallback` / `core.poll_mergeable_state` → `mcp_coder.workflows.fix_conflict.steps.*`;
  - `core.post_issue_comment` → `mcp_coder.workflow_steps.notices.post_issue_comment`;
  - `core.apply_final_label` → `mcp_coder.workflow_utils.runtime.apply_final_label`;
  - `core.resolve_merge_issue_number` / `run_auto_merge` / `finish_auto_merge` → `mcp_coder.workflow_steps.merge_finish.*`;
  - `core.handle_workflow_failure` → `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure`;
    crash vs deliberate told apart by category (`pr_merge_conflict` vs `merge_conflict_failed`).
- `tests.rebase_fixtures.patched` keeps patching rebase internals at their defining module.
- Must still pass: `test_auto_merge_end_line_precedes_auto_merge`; durations normalised by
  the `_DURATION` regex; `Fix conflict: ok - …` does not match `SECTION_PATTERN`.

## Docs — `docs/architecture/workflows.md`

- Contracts: add **Notice steps** (post a comment, the run continues; e.g.
  `workflow_steps/notices.py`) next to terminal outcome steps; drop the notice line from
  "Later extensions". Ensure the `runtime.py` module docstring names notice steps.
