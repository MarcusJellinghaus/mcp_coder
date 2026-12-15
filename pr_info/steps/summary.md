# Summary: implement as a layered workflow script (#1887)

Paths are relative to `src/mcp_coder/` unless they start with `tests/`, `docs/` or a repo-root file.

## Goal

Convert the `implement` workflow to the layers, contracts and runtime of #1886
(`docs/architecture/workflows.md`), as `create_plan` already is:

- `workflows/implement/core.py` holds only the business rules (the script) and the entry point.
- Steps raise `WorkflowAbort`; the workflow runtime (`workflow_utils/runtime.py`) reports
  failures, applies the success label, logs the end line and runs the crash net.
- The three C901 hotspots (`run_implement_workflow` 37, nested `body` 31,
  `task_processing._run_task` 22) end at ≤ 15 with their `noqa: C901` removed.
- Behaviour stays identical: exit codes, labels, comments (incl. "Next step" and "Work saved"),
  console and step lines, phase names.

## Architectural / design changes

| Before | After |
|---|---|
| `core.run_implement_workflow` builds a `fail` partial, an `abort_checks` closure, a `body` closure and a `build_comment` closure, then calls `run_guarded` itself | `core.run_implement_workflow` builds a frozen `RunContext`, runs the two entry-point steps, then `return run_workflow(run, implement)` |
| Mutable `Progress` dataclass (completed / total) | Local `completed` counter in the script; the round cap comes from the checkbox total returned by a step; the comment's "Progress" line is read from the tracker file |
| `failure_reporting._fail` builds the comment and calls `handle_workflow_failure` | Steps raise `WorkflowAbort(reason, stage, message, fields=...)`; the runtime's `_report_abort` reports it |
| `failure_reporting._comment_parts` (Category / Progress / Uncommitted Changes) | `definition.comment_parts`, wired as the definition's `failed_parts` and `crashed_parts` |
| Success label and end line computed inside `body` | Definition rule `success_label` and `end_line(result, elapsed)`; the script returns `ImplementResult(completed)` |
| `FAILURE_LABELS`, `CATEGORY_DISPLAY` in `failure_reporting.py` | Public names in `definition.py` |
| `append_detail` in `failure_reporting.py` | `blocked.py` (already imported by `check_loop` and `task_processing`) |
| Rescue commit via nested `abort_checks` closure | Named step `abort_after_checks(run, abort)`: `rescue_commit`, then re-raise with a `("Work saved", rescue)` field |
| Seven `if outcome.reason == ...` branches in `body` | `steps.task_abort(outcome)`: one table of message builders plus two fixed rules |
| `_final_check_failure` in `core.py` | `steps.final_checks_abort(checks)` |
| `branch_moved` "Next step" via `_fail(next_step=...)` (comment only) | `WorkflowAbort(..., fields=(("Next step", ...),))` — comment only, banner unchanged |
| `_log_tracker_overview` and the progress-total loop in `core.py` | Technical helpers in `task_tracker_prep.py`, called by the step `log_start_progress` |
| `failure_reporting.py` | Deleted |

### The script (target shape of `core.py`)

```python
def implement(run: RunContext) -> ImplementResult:
    require_formatter_config(run)
    prepare_tracker(run)
    round_cap = max(log_start_progress(run) + 10, 20)
    completed = 0
    for _ in range(round_cap):
        outcome = implement_next_task(run)
        if outcome.reason == "no_tasks":
            break
        if not outcome.success:
            abort = task_abort(outcome)
            if outcome.checks_failed:
                abort_after_checks(run, abort)
            raise abort
        completed += 1
        report_task_done(run, completed)
    else:
        raise WorkflowAbort(
            "general",
            "Task implementation",
            f"Stopped after {round_cap} rounds without completing all tasks",
        )
    checks = run_final_checks(run)
    if checks.status != "clean":
        abort_after_checks(run, final_checks_abort(checks))
    format_after_checks(run)
    commit_check_fixes(run)
    finalise(run)
    check_ci(run)
    return implement_result(run, completed)
```

Entry point: `start_time = time.time()` (read once) → `RunContext(issue_number=None, definition=IMPLEMENT, ...)`
→ `if not prerequisites_ok(run): return 1` → `rebase_onto_parent(run)` → `return run_workflow(run, implement)`.
The entry-point steps run before the runtime (no label, no comment, no safety net) and never raise `WorkflowAbort`.

### Accepted deviations (list them in the PR)

- The failure comment is reported after the `task_tracker_prep` phase has ended (phase ends `status=error`), no longer nested inside it.
- The final DEBUG progress summary is logged before the success label, not after it.
- An unknown task-outcome reason becomes a `general` abort (unreachable today; previously it fell through as a completed task).

## Files

### Created

- `src/mcp_coder/workflows/implement/definition.py` — `IMPLEMENT` definition, tables, `ImplementResult`, comment parts, success label, end line, step texts.
- `src/mcp_coder/workflows/implement/steps.py` — entry-point steps, step wrappers, `task_abort`, `final_checks_abort`, `abort_after_checks`.
- `tests/workflows/implement/test_definition.py`
- `tests/workflows/implement/test_steps.py` (split into `test_steps_checks.py` / `test_steps_ci.py` if it nears the file-size limit)

### Modified

- `src/mcp_coder/workflows/implement/core.py` — script + entry point only.
- `src/mcp_coder/workflows/implement/task_processing.py` — `_run_task` split; `append_detail` import.
- `src/mcp_coder/workflows/implement/check_loop.py` — `append_detail` import.
- `src/mcp_coder/workflows/implement/blocked.py` — receives `append_detail`.
- `src/mcp_coder/workflows/implement/task_tracker_prep.py` — receives `_log_tracker_overview` and `count_tracker_tasks`; `TrackerPrepError` docstring.
- `src/mcp_coder/workflows/review/handoff.py` — stale "Mirrors `implement/core.py`" comment.
- `.importlinter` — `mcp_coder.workflows.implement.core` in `workflow_scripts`.
- `docs/architecture/workflows.md` — drop the `implement:` "Known gaps" entry; drop `implement` from "Different end lines"; "Rule of two" names `implement` as a current user of `require_formatter_config`.
- `docs/hub/data-inventory/repo.md` — `get_repo_flag` citation → `implement/definition.py`.
- `vulture_whitelist.py` — stale implement entries.
- Tests in `tests/workflows/implement/`: `conftest.py`, `test_core.py`, `test_core_auth.py`, `test_core_check_abort.py`, `test_core_failure_categories.py`, `test_core_failure_routing.py`, `test_core_final_check.py`, `test_core_rebase.py`, `test_core_safety_net.py`, `test_core_sigterm.py`, `test_core_workflow.py`, `test_output_lines.py`, `test_phase_lines.py`, `test_task_processing_blocked.py` (receives the `append_detail` tests), `test_task_tracker_prep.py` (`count_tracker_tasks` tests).
- `tests/test_formatter_mocks_fixture.py` — reads `run_formatters` from `implement.steps` instead of `implement.core`.

### Deleted

- `src/mcp_coder/workflows/implement/failure_reporting.py`
- `tests/workflows/implement/test_failure_reporting.py` (its tests move to `test_definition.py`, `test_steps.py` and the workflow tests)

## Steps

1. Split `task_processing._run_task` to C901 ≤ 15 (extract function, behaviour unchanged).
2. Add `definition.py`; move `FAILURE_LABELS`, `CATEGORY_DISPLAY`, the comment parts and `append_detail`.
3. Add `steps.py` with every step wrapper and its tests; move the tracker-overview helpers (core still unconverted).
4. Switch `core.py` to the script + `run_workflow`; delete `failure_reporting.py`; migrate tests.
5. Import contract, docs, whitelist, stale comment and docstring.

## Coordination

- #1890 (rebase package) may land first: then use its names (`workflow_steps.rebase` package, public `attempt_rebase_and_push`, `WARN_REASONS`, `rebase_outcome_line`) in `steps.rebase_onto_parent` and its patch targets.
- #1548, #1150, #1011 touch the same files; whichever lands second rebases.
