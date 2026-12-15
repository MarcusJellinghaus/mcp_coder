# Step 3: Add `steps.py` with every step wrapper; move the tracker-overview helpers

See `pr_info/steps/summary.md` for the overall design and the target script. This step adds
the steps and their unit tests; `core.py` is switched over in step 4 and still runs its old
code here (except that it imports the moved tracker-overview helper).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Create `src/mcp_coder/workflows/implement/steps.py` with the entry-point steps and the step
> wrappers listed below, modelled on `src/mcp_coder/workflows/create_plan/steps.py`. Each step
> takes the `RunContext`, calls one technical helper and returns its result or raises
> `WorkflowAbort`; texts, log lines and log levels are copied from today's
> `workflows/implement/core.py`. Move `_log_tracker_overview` from `core.py` to
> `task_tracker_prep.py` as public `log_tracker_overview` and add `count_tracker_tasks` there.
> Write the tests first in `tests/workflows/implement/test_steps.py`, with helpers patched where
> `steps.py` imports them. Do not change `core.py` beyond the moved helper's import.

## WHERE

- New: `src/mcp_coder/workflows/implement/steps.py`
- Modified: `src/mcp_coder/workflows/implement/task_tracker_prep.py`
  (`log_tracker_overview`, `count_tracker_tasks`), `core.py` (imports `log_tracker_overview`)
- New: `tests/workflows/implement/test_steps.py` (split into `test_steps_checks.py` /
  `test_steps_ci.py` if it nears the file-size limit)
- Modified: `tests/workflows/implement/test_output_lines.py` (`TestTrackerOverview` imports
  `log_tracker_overview` from `task_tracker_prep`)
- Modified: `tests/workflows/implement/test_task_tracker_prep.py` (`count_tracker_tasks` tests)
- Modified: `tests/workflows/implement/conftest.py` (autouse `_stub_head_sha` stubs both
  `core.get_latest_commit_sha` and `steps.get_latest_commit_sha`, so the `check_ci` tests never
  read real git)

## WHAT

`task_tracker_prep.py`:

```python
def log_tracker_overview(project_dir: Path) -> None:   # moved unchanged from core._log_tracker_overview
def count_tracker_tasks(project_dir: Path) -> int:
    """Sum of every step's checkbox total from get_step_progress; 0 on any error (cosmetic,
    the round cap has a floor)."""
```

`steps.py` (all public; `Raises:` sections documented, `# noqa: DOC502` where a sub-call raises):

```python
# Entry-point steps: run before run_workflow, never raise WorkflowAbort
def prerequisites_ok(run: RunContext) -> bool
def rebase_onto_parent(run: RunContext) -> None

# Script steps
def require_formatter_config(run: RunContext) -> None
def prepare_tracker(run: RunContext) -> None
def log_start_progress(run: RunContext) -> int
def implement_next_task(run: RunContext) -> TaskOutcome
def report_task_done(run: RunContext, completed: int) -> None
def task_abort(outcome: TaskOutcome) -> WorkflowAbort
def abort_after_checks(run: RunContext, abort: WorkflowAbort) -> NoReturn
def run_final_checks(run: RunContext) -> CheckOutcome
def final_checks_abort(checks: CheckOutcome) -> WorkflowAbort
def format_after_checks(run: RunContext) -> None
def commit_check_fixes(run: RunContext) -> None
def finalise(run: RunContext) -> None
def check_ci(run: RunContext) -> None
def implement_result(run: RunContext, completed: int) -> ImplementResult
```

## HOW

- Imports in `steps.py`: `prepare_llm_environment`, `LLMAuthError`, `LLMTimeoutError`,
  `McpServersUnavailableError`, `get_current_branch_name`, `get_full_status`,
  `get_latest_commit_sha`, `OUTPUT`, `check_and_fix_ci`, `workflow_steps.commit`
  (`BRANCH_MOVED_NEXT_STEP`, `PushRejectedError`, `commit_changes`, `push_changes`,
  `run_formatters`, and the module itself for `commit.require_formatter_config`),
  `workflow_steps.rebase` (`WARN_REASONS`, `_attempt_rebase_and_push`, `rebase_outcome_line`;
  if #1890 has landed, use its package and public `attempt_rebase_and_push`),
  `WorkflowAbort`, `exception_summary`, `llm_failure_reason`, `log_phase`, `RunContext`,
  `log_step`, and the implement modules (`blocked`, `check_loop`, `constants`, `definition`,
  `finalisation`, `prerequisites`, `task_processing`, `task_tracker_prep`).
- `require_formatter_config` → `commit.require_formatter_config(run, reason="general", stage="Formatter configuration")`.
- `prepare_tracker`: inside `with log_phase("task_tracker_prep"):` call `prepare_task_tracker(...)`;
  `except TrackerPrepError as exc: raise WorkflowAbort(exc.reason, exc.stage, str(exc)) from exc`
  (the phase ends with `status=error`).
- `log_start_progress`: `log_progress_summary(p)`, `log_tracker_overview(p)`, `return count_tracker_tasks(p)`.
- `report_task_done`: `logger.info(f"Completed {completed} task(s). Checking for more...")`, then
  `log_progress_summary(p, logging.DEBUG)`.
- `implement_result`: when `completed > 0`, `log_progress_summary(p, logging.DEBUG)`; return `ImplementResult(completed)`.
- `run_final_checks`: `log_step(run.definition, "final_checks")`; `env_vars = prepare_llm_environment(p)`;
  `check_and_fix(p, 0, provider, env_vars, mcp_config, settings_file, entry="implement_final")`
  with `marker = read_and_clear_blocked(p)` in a `finally` (keep today's comment on why);
  clean + marker → `CheckOutcome("blocked", marker)`.
- `check_ci`: `log_step(run.definition, "ci_check")` replaces the `implement_label()` line.

## ALGORITHM

`task_abort` — one table plus two fixed rules (stage is always `"Task implementation"`):

```
_TASK_MESSAGES = {"blocked": d, "auth": d,
  "timeout": append_detail("LLM timed out during task processing", d),
  "mcp_unavailable": append_detail("MCP servers unavailable during task processing", d),
  "no_changes_after_retries": f"Task produced no file changes after {MAX_NO_CHANGE_RETRIES} retry attempts",
  "no_progress_after_retries": today's text (+ f" — last task: {d}" when d),
  "error": d or "Task processing failed"}          # values are Callable[[str], str]
if reason == "blocked": logger.error("Implementation blocked: %s", detail)
build = _TASK_MESSAGES.get(reason, _TASK_MESSAGES["error"])
mapped = reason if reason in _TASK_MESSAGES and reason != "error" else ("check_error" if reason == "error" and checks_failed else "general")
return WorkflowAbort(mapped, "Task implementation", build(detail))
```

`abort_after_checks`:

```
rescue = rescue_commit(run.project_dir, abort.reason)      # never raises
raise WorkflowAbort(abort.reason, abort.stage, abort.message, abort.next_step,
                    fields=(*abort.fields, ("Work saved", rescue)))
```

`final_checks_abort` (stage `"Final checks"`; today's `_final_check_failure`):

```
cap → ("checks_exhausted", detail);  error → ("check_error", detail)
blocked → logger.error("Implementation blocked: %s", detail); ("blocked", detail)
auth → ("auth", detail)
else → (status, append_detail("LLM failure during final checks", detail))
```

`commit_check_fixes` (stage `"Post-implementation commit"`, reason `general`):

```
status = get_full_status(p); if no staged/modified/untracked: logger.info("No changes from final checks - skipping commit"); return
logger.info("Committing final check fixes...")
if not commit_changes(p, provider, mcp_config=..., settings_file=...): logger.error(...); raise "Failed to commit final check fixes"
if not push_changes(p): logger.error(...); raise "Failed to push final check fixes"
```

`finalise`: `try: ok = run_finalisation(...)`; `except LLMAuthError as exc: raise WorkflowAbort("auth", "Finalisation", exception_summary(exc)) from exc`;
`if not ok: logger.warning("Finalisation encountered issues - continuing anyway")`. Only `LLMAuthError` is caught.

`check_ci`:

```
branch = get_current_branch_name(p); if not branch: logger.error("Could not determine current branch - skipping CI check"); return
log_step(run.definition, "ci_check")
try: ok = check_and_fix_ci(project_dir=p, branch=branch, provider=..., mcp_config=..., settings_file=..., expected_sha=get_latest_commit_sha(p))
except (LLMAuthError, LLMTimeoutError, McpServersUnavailableError) as exc: reason = llm_failure_reason(exc) or "general"; message = exception_summary(exc) if reason == "auth" else "LLM failure during CI failure analysis"; raise WorkflowAbort(reason, "CI pipeline analysis", message) from exc
except PushRejectedError as exc: raise WorkflowAbort("branch_moved", "CI pipeline fix", str(exc), fields=(("Next step", f"{BRANCH_MOVED_NEXT_STEP} Then set `status-05:plan-ready`."),)) from exc
if not ok: logger.error("CI check failed after maximum fix attempts"); raise WorkflowAbort("ci_fix_exhausted", "CI pipeline fix", "CI check failed after maximum fix attempts")
```

`prerequisites_ok` and `rebase_onto_parent`: today's code from `run_implement_workflow` unchanged
(`log_phase("prerequisites")` + short-circuit `and` chain + `phase.fail()`; rebase level from
`WARN_REASONS`, tail `"continuing"` for `push_failed`, else `"continuing without rebase"`).

## DATA

- `task_abort`, `final_checks_abort` → `WorkflowAbort` (not raised).
- `abort_after_checks` → `NoReturn`; the re-raised abort keeps existing `fields` and adds `("Work saved", <rescue result>)`.
- `implement_result` → `ImplementResult(completed)`.

## Tests (write first) — `test_steps.py`

Patch helpers at `mcp_coder.workflows.implement.steps.<name>`; build a `RunContext` with
`definition=IMPLEMENT`, `issue_number=None`. Use `pytest.raises(WorkflowAbort)`.

- `prerequisites_ok`: all true → True; first false short-circuits the rest → False.
- `rebase_onto_parent`: ok → no line; `conflict` → OUTPUT line `"…; continuing without rebase"`;
  `push_failed` → WARNING `"…; continuing"`.
- `require_formatter_config`: error → abort `general` / `"Formatter configuration"` (patch
  `mcp_coder.workflow_steps.commit.check_formatter_config`).
- `prepare_tracker`: `TrackerPrepError("general", "x")` → abort `general` / `"Task tracker validation"` / `"x"`.
- `log_start_progress` returns `count_tracker_tasks`' value (patch `steps.count_tracker_tasks`).
- `task_abort`: one parametrized case per reason (`blocked`, `timeout` with and without detail,
  `mcp_unavailable`, `auth`, `no_changes_after_retries`, `no_progress_after_retries` with and without
  detail, `error` with `checks_failed` True/False and empty detail, unknown reason → `general`);
  `blocked` logs `Implementation blocked: …` at ERROR.
- `abort_after_checks`: calls `rescue_commit(p, abort.reason)`; raised abort keeps reason / stage /
  message / existing fields and ends with `("Work saved", "pushed abc")`.
- `run_final_checks`: logs `"Implement: final checks"`; clean + marker → `blocked`; marker cleared even when `check_and_fix` raises.
- `final_checks_abort`: one case per status (`cap`, `error`, `blocked`, `auth`, `timeout`).
- `format_after_checks`, `commit_check_fixes` (no changes → no commit; commit fail; push fail), `finalise`
  (False → warning only; `LLMAuthError` → `auth` / `"Finalisation"`; `RuntimeError` propagates).
- `check_ci` (`steps.get_latest_commit_sha` is stubbed by the autouse `_stub_head_sha`):
  no branch → error line, `check_and_fix_ci` not called; success; `LLMTimeoutError` →
  `timeout` / `"CI pipeline analysis"` / fixed text; `LLMAuthError` → `auth` with the summary;
  `PushRejectedError` → `branch_moved`, `next_step is None`, `fields` holds the Next step text;
  False → `ci_fix_exhausted`; another exception propagates.
- `implement_result`: returns `ImplementResult(n)`; DEBUG summary only when `n > 0`.

## Tests (write first) — `test_task_tracker_prep.py`

- `count_tracker_tasks`: sums every step's checkbox total; returns 0 when `get_step_progress`
  raises (patch `task_tracker_prep.get_step_progress`).

## Done when

- New tests and all existing implement tests pass; `core.py` behaviour unchanged.
