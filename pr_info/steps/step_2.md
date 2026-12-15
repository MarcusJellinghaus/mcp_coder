# Step 2 — fix_ci as a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write/adjust the tests first, then the implementation. Behaviour stays identical except
> the listed Elapsed deviation. One commit.

## WHERE

- New: `src/mcp_coder/workflow_steps/branch.py`
- Modified: `src/mcp_coder/workflow_steps/merge_finish.py` (add `auto_merge_after_fix`)
- New: `src/mcp_coder/workflows/fix_ci/definition.py`, `src/mcp_coder/workflows/fix_ci/steps.py`
- Rewritten: `src/mcp_coder/workflows/fix_ci/core.py`
- `.importlinter` (add `mcp_coder.workflows.fix_ci.core` to `workflow_scripts`)
- Tests: new `tests/workflow_steps/test_branch.py`, `tests/workflows/fix_ci/test_steps.py`;
  extend `tests/workflow_steps/test_merge_finish.py`; re-point
  `tests/workflows/fix_ci/test_core.py`, `test_output_lines.py`, `test_phase_lines.py`
- `docs/architecture/workflows.md`

## WHAT

`workflow_steps/branch.py` (shared steps; take the run context):

```python
def current_branch(run: RunContext) -> str | None
    # log_phase("branch_lookup"); phase.fail() when None; after the phase:
    # logger.error("Could not determine current branch")
def head_sha(run: RunContext) -> str | None          # get_latest_commit_sha(run.project_dir)
def refresh_if_head_moved(run: RunContext, branch: str, head_before: str | None) -> None
    # if get_latest_commit_sha(...) != head_before:
    #   OUTPUT "New commits were pushed; refreshing PR description"
    #   refresh_pr_description(run.project_dir, branch, run.provider, run.mcp_config, run.settings_file)
```

`workflow_steps/merge_finish.py` (terminal outcome step):

```python
def auto_merge_after_fix(run: RunContext, branch: str) -> int
    # issue = resolve_merge_issue_number(run.project_dir, branch)
    # outcome = run_auto_merge(run.project_dir, branch)
    # return finish_auto_merge(run.project_dir, outcome,
    #     from_label_id=run.definition.busy_label_id, issue_number=issue,
    #     update_issue_labels=run.update_issue_labels, post_issue_comments=run.post_issue_comments)
```

`fix_ci/definition.py`:

```python
FAILURE_LABELS = {"general": "pr_ci_failed"}
CATEGORY_DISPLAY = {"general": "General", "auth": "Auth", "timeout": "Llm Timeout",
                    "mcp_unavailable": "Mcp Unavailable", "branch_moved": "Branch Moved",
                    "ci_fix_exhausted": "Ci Fix Exhausted"}
def success_label(_project_dir: Path) -> str: return "pr_created"
def failed_parts(run: RunContext, reason: str) -> CommentParts
    # ([("Category", CATEGORY_DISPLAY.get(reason, "General"))], None)
FIX_CI = WorkflowDefinition(display_name="CI Fix", busy_label_id="fixing_ci",
    failure_labels=FAILURE_LABELS, step_texts={}, success_label_id=success_label,
    failed_parts=failed_parts, crash_label_id="ci_fix_failed")
```

`fix_ci/steps.py`:

```python
def fix_ci_until_green(run: RunContext, branch: str) -> tuple[bool, WorkflowAbort | None]
```

`fix_ci/core.py`:

```python
def fix_ci(run: RunContext) -> int | None          # the script
def run_fix_ci_workflow(project_dir, provider, mcp_config=None, settings_file=None,
                        update_issue_labels=False, post_issue_comments=False,
                        auto_merge=False) -> int   # signature unchanged
```

## HOW

- Script imports only runtime, `failure_handling.WorkflowAbort`, `workflow_steps.commit.require_formatter_config`,
  `workflow_steps.branch`, `workflow_steps.merge_finish.auto_merge_after_fix`, and its own
  `definition` / `steps` — no `llm`, no `mcp_workspace_git`.
- Entry point: `RunContext(project_dir=..., issue_number=None, ..., start_time=time.time(),
  definition=FIX_CI, auto_merge=auto_merge)`; `return run_workflow(run, fix_ci)`.
- The success label comes from the runtime: `apply_final_label(project_dir, "fixing_ci",
  "pr_created")` (three positional, issue `None`), only with `update_issue_labels`.
- `fix_ci_until_green` keeps the current call `check_and_fix_ci(project_dir, branch,
  provider, mcp_config, settings_file)` inside `log_phase("ci_fix_flow")`, `phase.fail()`
  when not ok.
- Delete `_fail` and `_LLM_FAILURE_CATEGORY_DISPLAY`.

## ALGORITHM

Script:

```
require_formatter_config(run, reason="general", stage="Formatter configuration")
branch = current_branch(run); if branch is None: return 1
head_before = head_sha(run)
green, llm_abort = fix_ci_until_green(run, branch)   # raises branch-moved abort: no refresh
refresh_if_head_moved(run, branch, head_before)
if llm_abort: raise llm_abort
if not green: raise WorkflowAbort("ci_fix_exhausted", "CI pipeline fix", "CI check failed after maximum fix attempts")
if run.auto_merge: return auto_merge_after_fix(run, branch)
return None
```

`fix_ci_until_green`:

```
try: phase ci_fix_flow → ok = check_and_fix_ci(...); return ok, None
except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc:
    reason = llm_failure_reason(exc) or "general"
    return False, WorkflowAbort(reason, "CI pipeline analysis", exception_summary(exc) if reason == "auth" else str(exc))
except PushRejectedError as exc:
    raise WorkflowAbort("branch_moved", "CI pipeline fix", str(exc),
        fields=(("Next step", f"{BRANCH_MOVED_NEXT_STEP} Then set `status-10:pr-created` so CI is re-detected."),)) from exc
```

## DATA

- Abort reasons: `general`, `auth`, `timeout`, `mcp_unavailable`, `branch_moved`,
  `ci_fix_exhausted` — all map to label `pr_ci_failed`; crash → `ci_fix_failed`, "CI Fix Crashed".
- Next step only in `fields` (comment), never in the banner (`next_step` stays `None`).
- Script returns `1` (no branch), the auto-merge rc (always `int`, even 0), or `None`.

## Tests

- `tests/workflow_steps/test_branch.py`: branch found / `None` (ERROR line, phase error);
  refresh skipped when HEAD unchanged; refresh + OUTPUT line when moved.
- `tests/workflow_steps/test_merge_finish.py`: `auto_merge_after_fix` passes
  `from_label_id=run.definition.busy_label_id`, the resolved issue and the run flags; returns
  the `finish_auto_merge` rc.
- `tests/workflows/fix_ci/test_steps.py`: `fix_ci_until_green` → `(True, None)`, `(False, None)`;
  each typed LLM error → returned abort with reason / stage / message; `PushRejectedError` →
  raised `WorkflowAbort` with the Next-step field; other exception propagates.
- Re-point existing fix_ci tests (behaviour assertions unchanged):
  - `core.get_current_branch_name` / `core.get_latest_commit_sha` / `core.refresh_pr_description`
    → `mcp_coder.workflow_steps.branch.*`;
  - `core.check_and_fix_ci` → `mcp_coder.workflows.fix_ci.steps.check_and_fix_ci`;
  - `core.check_formatter_config` → `mcp_coder.workflow_steps.commit.check_formatter_config`;
  - `core.apply_final_label` → `mcp_coder.workflow_utils.runtime.apply_final_label`;
  - `core.resolve_merge_issue_number` / `run_auto_merge` / `finish_auto_merge` →
    `mcp_coder.workflow_steps.merge_finish.*`;
  - `core.handle_workflow_failure` → `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure`
    (positional args: `call.args[0]` is the `WorkflowFailure`, `call.args[1]` the comment).
    Tests that patch both the deliberate and the crash handler now tell them apart by
    `failure.category` (`pr_ci_failed` vs `ci_fix_failed`) or the comment heading.
- Comment assertions: Category / Stage / Error / Next step unchanged; Elapsed now present.
- Must still pass: `test_push_rejected_skips_refresh_with_moved_head`,
  `test_unexpected_exception_skips_refresh`, `test_fix_ci_output_line_set` (exactly one label
  line), the output-lines test asserting exactly the refresh line.

## Docs — `docs/architecture/workflows.md`

- Rule-of-two example: `fix_ci` now uses `require_formatter_config` (drop "takes it over when converted").
- Terminal outcome steps: add the shared `auto_merge_after_fix` (`workflow_steps/merge_finish.py`).
