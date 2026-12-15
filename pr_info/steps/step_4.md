# Step 4: Convert review to a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`. Update the review tests first (patch targets, the formatter pre-flight test, the crash-path tests), then write the new `steps.py`, rewrite `core.py` as script + entry point, remove `handoff._fail`, delete `test_handoff_fail.py` and add `core` to the `workflow_scripts` import contract. Behaviour must stay identical apart from the deviations listed in the summary. Produce one commit.

## WHERE

- New content: `src/mcp_coder/workflows/review/steps.py`: step wrappers, `RoundState`, constants.
- Rewrite: `src/mcp_coder/workflows/review/core.py`: script + entry point only.
- `src/mcp_coder/workflows/review/handoff.py`: delete `_fail`. Remove the imports that only `_fail` used: `WorkflowFailure`, `handle_workflow_failure`, and any others left unused.
- `.importlinter`: add `mcp_coder.workflows.review.core` to `source_modules` of `[importlinter:contract:workflow_scripts]`.
- Tests: see the Tests section below.

## WHAT: `steps.py`

Constants move here from `core.py`: `REVIEW_MAX_ROUNDS = 5`, `EMPTY_REPORT_RETRIES = 3`, and `CI_NOTE` (today's `_CI_NOTE`, same text, made public because the script reads it).

```python
@dataclass(kw_only=True)
class RoundState:
    """Loop state of one review run; only the script assigns its fields."""
    run_number: int
    base_branch: str | None
    supervisor_sid: str | None = None
    pending_ci_note: str | None = None
    pending_noop_note: str | None = None
    last_verdict: Verdict | None = None   # as parsed, before the severity floor
    pending_log: tuple[Path, int] | None = None   # (log path, round that wrote it)
```

Step wrappers. Each takes `run: RunContext` and gets the lane config via `review_config(run)`; `label = config.round_label(state.run_number, n)`.

| Step | Signature | Does / raises |
|---|---|---|
| `require_formatter_config` | `(run) -> None` | `check_formatter_config(project_dir, warn_legacy_key=True)`; error → `raise review_abort(config, "general", details=error)` |
| `require_no_open_tasks` | `(run) -> None` | `check_open_tasks_gate`; a reason → `raise review_abort(config, reason, details=details)` |
| `land_round_log` | `(run, state, *, push: bool) -> None` | no-op without `state.pending_log`; else `_flush_round_log(project_dir, round_log_message(config, run_number, logged_round), only=path, push=push)` |
| `capture_head` | `(run) -> str \| None` | `get_latest_commit_sha(project_dir)` |
| `fetch_pr_feedback` | `(run, n) -> tuple[BranchStatusReport, str \| None]` | `branch_status` phase around `collect_branch_status`; undeterminable warning (today's text); returns `(status, reviewer._pr_feedback_note(status.pr_feedback_text))` |
| `run_reviewer` | `(run, state, n, pr_note) -> tuple[str, str \| None]` | OUTPUT `"%s: reviewer starting"`; empty-report retry loop; exception → abort; exhausted → abort `general` "Reviewer returned an empty report 3 times"; returns `(report, reviewer_sid)` |
| `get_verdict` | `(run, state, n, report, status) -> tuple[Verdict, str \| None]` | `supervisor_input(report, status, state.pending_noop_note)`; OUTPUT `"%s: supervisor triage"`; `reviewer._get_verdict(...)`; exception → abort; `None` → abort `general` "Supervisor verdict could not be parsed after repair retries" |
| `floor_verdict` | `(run, state, n, verdict, report) -> Verdict` | `_apply_severity_floor(verdict, report, n, config, state.pending_ci_note or state.pending_noop_note, label)`; then OUTPUT `"%s verdict: '%s'"` |
| `format_before_ci_gate` | `(run) -> None` | `_flush_round_log(project_dir, FORMAT_BEFORE_GATE_MESSAGE, push=False)` |
| `run_after_steps` | `(run, state, n, *, is_dismiss) -> tuple[str \| None, RebaseOutcome \| None, str \| None]` | `after_steps._after_steps(config, ..., is_dismiss=..., round_label=label)` |
| `check_ci_proven` | `(run) -> tuple[str \| None, str \| None]` | `check_ci_proven_gate(project_dir)` |
| `log_round` | `(run, state, n, report, verdict, *, changes, escalate_reason=None) -> Path` | `write_round_log(..., findings=report, decisions=format_verdict(verdict), ...)` |
| `abort_round` | `(run, state, n, report, verdict, *, reason, log_reason=None, changes=None, details=None, exc=None) -> NoReturn` | see ALGORITHM |
| `require_reviewer_session` | `(run, state, n, report, verdict, reviewer_sid) -> str` | `None` → today's `logger.error(...)` + `abort_round(reason="general", log_reason="no-reviewer-session", details="Reviewer returned no session id")` |
| `apply_fixes` | `(run, state, n, report, verdict, reviewer_sid: str) -> list[str]` | OUTPUT `"%s: applying fixes"`; resume the reviewer with `tasks=verdict.tasks, ci_note=None`; exception → `abort_round(reason=llm_failure_reason(exc) or "general", exc=exc)`; returns `parse_task_outcomes(report_text(response))` |
| `commit_and_push_fixes` | `(run, state, n, report, verdict) -> None` | `run_formatters` (result ignored); `commit_changes(..., label=label)` fails → `abort_round(reason="commit-failed")`; `push_changes` fails → `abort_round(reason="push-failed")` |
| `round_applied` | `(run, sha_before) -> bool` | `after_steps.round_applied(project_dir, sha_before)` (import the module, because the names clash) |
| `finish_dismissed` (terminal) | `(run, state, n, report, verdict) -> int` | `log_round(changes="dismiss")`; whole-tree `_flush_round_log`; `_set_label(config, project_dir, config.success_label_id, run.update_issue_labels)`; rc 0 → OUTPUT `"%s: dismissed after %d round(s) in %s"` with `time.time() - run.start_time`; returns rc |
| `hand_off` (terminal) | `(run, state, n, log_path, *, category=None, reason=None, rebase=None) -> int` | `_route_to_human(config, project_dir, issue_number=run.issue_number, ..., run_number=state.run_number, round_number=n, start_time=run.start_time, ...)` |
| `fail_open_ci_finding` | `(run, state) -> NoReturn` | `land_round_log(run, state, push=True)`; `raise review_abort(config, "ci", round_number=REVIEW_MAX_ROUNDS, verdict=state.last_verdict)` |

Every reviewer or supervisor exception abort is built as:

```python
raise review_abort(config, llm_failure_reason(exc) or "general",
                   round_number=n, verdict=state.last_verdict, exc=exc) from exc
```

These aborts write no round log.

## WHAT: `core.py`

```python
def review(run: RunContext, *, state: RoundState) -> int
def _review_round(run, state, round_number, phase: Phase) -> int | None   # None = next round
def _on_dismiss(run, state, round_number, report, verdict, phase: Phase) -> int
def _on_tasks(run, state, round_number, report, verdict, reviewer_sid, sha_before) -> int | None
def run_review_workflow(config, project_dir, provider, mcp_config=None, settings_file=None,
                        update_issue_labels=False, post_issue_comments=False) -> int  # signature unchanged
```

Imports are limited to:
- `.steps` (steps, `RoundState`, `REVIEW_MAX_ROUNDS`, `CI_NOTE`);
- `.definition`;
- `.after_steps._resolve_context`;
- `.review_log.next_run_number`;
- `.reviewer.noop_note` (pure text);
- `log_phase`, `Phase`;
- `RunContext` and `run_workflow`;
- `functools.partial`, `time`, `logging`.

No `mcp_workspace_git`, `checks.branch_status`, `workflow_steps.commit` or `failure_handling` imports remain.

## ALGORITHM

```
review: formatter step; if enforce_implementation_gates: require_no_open_tasks
  for n in 1..MAX: with log_phase("review_round", step=n) as phase: rc = _review_round(...); if rc is not None: return rc
  if state.pending_ci_note: fail_open_ci_finding(run, state)
  return hand_off(run, state, MAX, path of state.pending_log or None, category="Round limit reached", reason=f"{MAX} rounds without converging")
_review_round: land_round_log(push=False); state.pending_log = None; sha_before = capture_head(run)
  status = pr_note = None; if config.thread_pr_feedback: status, pr_note = fetch_pr_feedback(run, n)
  report, reviewer_sid = run_reviewer(...); verdict, state.supervisor_sid = get_verdict(...)
  state.last_verdict = verdict; verdict = floor_verdict(...)
  dismiss → _on_dismiss; escalate → hand_off(log_round(changes="escalate", escalate_reason=verdict.escalate_reason),
      category="Escalated by supervisor", reason=verdict.escalate_reason); else → _on_tasks
_on_dismiss: if config.run_after_steps: format_before_ci_gate; reason, rebase, ci_detail = run_after_steps(is_dismiss=True)
  details = None; if reason is None and config.enforce_implementation_gates: reason, details = check_ci_proven(run)
  "rebase" → hand_off(log_round(changes="rebase-needed", escalate_reason="rebase"), rebase=rebase)
  reason → abort_round(reason=reason, changes=details or reason, details=details or ci_detail)
  rc = finish_dismissed(...); if rc: phase.fail(); return rc
_on_tasks: sid = require_reviewer_session; outcomes = apply_fixes; commit_and_push_fixes; applied = round_applied(run, sha_before)
  reason, rebase, ci_detail = run_after_steps(is_dismiss=False)
  "rebase" → hand_off(log_round(rebase-needed, rebase), rebase=rebase); "ci" → state.pending_ci_note = CI_NOTE
  other reason → abort_round(reason=reason, details=ci_detail); clean → state.pending_ci_note = None
  state.pending_noop_note = None if applied else noop_note(verdict.tasks, outcomes)
  state.pending_log = (log_round(changes="\n".join(["applied" if applied else "no-op", *outcomes])), n); return None
abort_round: logged = log_reason or reason; log_round(changes=changes or logged, escalate_reason=logged)
  _flush_round_log(project_dir, round_log_message(config, state.run_number, n))   # whole tree, push
  raise review_abort(config, reason, round_number=n, verdict=state.last_verdict, details=details, exc=exc) from exc
run_review_workflow: issue_number, base_branch = _resolve_context(config, project_dir); start_time = time.time()
  run_number = next_run_number(project_dir, config)
  run = RunContext(..., issue_number=issue_number, start_time=start_time, definition=review_definition(config))
  return run_workflow(run, partial(review, state=RoundState(run_number=run_number, base_branch=base_branch)))
```

Preserve:
- No `phase.fail()` before an abort: an abort that escapes `log_phase` already ends the phase with `error`.
- A hand-off label failure returns rc 1 without failing the round.
- Keep the explanatory comments from today's `core.py` that state *why* (for example, the log flush stays above `sha_before`; `applied` is measured before the after-steps). Put each one next to the line it explains, in the script or in the step.

## DATA

- The script always returns an `int` (0 or 1), so `run_workflow` returns it unchanged (the int rule).
- Aborts become rc 1 through the runtime; crashes go through the runtime's `run_guarded` net (general label, `## ❌ <Lane> Crashed`).
- Every function in `core.py` and `steps.py` is at C901 ≤ 15. Both `# noqa: C901  # complexity baseline, #1888` comments are gone, and no new `noqa: C901` is added.
- Every file stays under 750 lines.

## Tests (update first)

- `conftest.py` `env`:
  - The `core.run_formatters`, `commit_changes`, `push_changes`, `get_latest_commit_sha`, `round_applied` and `collect_branch_status` patches now target `steps`.
  - `handoff.handle_workflow_failure` becomes `monkeypatch.setattr(failure_handling, "handle_workflow_failure", ...)`. Keep the attribute name `env.handle_workflow_failure`, so the existing assertions stay unchanged.
  - `handoff.apply_final_label`, `handoff.IssueManager` and the `handoff` flush patches stay.
- `test_core_formatter_preflight.py`: patch `steps.check_formatter_config` instead of `core._fail`. Assert:
  - `env.handle_workflow_failure` was called once;
  - its `WorkflowFailure.category` is the lane's `general` label;
  - the comment contains `**Error:** No formatter declared: X`, `**Category:** General` and `**Stage:** Implementation Review`;
  - the reviewer never ran.
- `test_gates.py::TestGateWiredIntoCore`: `handoff.handle_workflow_failure` → `failure_handling.handle_workflow_failure`. The `core._resolve_context` patch stays valid.
- Crash-path tests in `test_core.py` and `test_core_failures.py` that patch `failure_handling.handle_workflow_failure` a second time: deliberate failures and crashes now share that patch point. Tell them apart by the comment title (`… Failed` vs. `… Crashed`), read from `call_args.args[1]`.
- `EMPTY_REPORT_RETRIES` now comes from `steps` (`test_core_failures.py`, `test_core_failure_detail.py`). `core.REVIEW_MAX_ROUNDS` stays valid.
- `test_output_lines.py`: the constant clock patch also covers `steps.time`, which the dismiss end line reads. `core.next_run_number` stays.
- Tests asserting keyword arguments of `handle_workflow_failure` now also see `issue_number=`.
- Tests asserting that `failure_comment` nests inside `review_round` move to the new order: the round's end line comes first (deviation 1). `test_impl_dismiss_logs_round_and_nested_phases` still passes unchanged.
- Delete `tests/workflows/review/test_handoff_fail.py`; `test_review_abort.py` covers it.
- Keep these assertions as they are: `test_exception_traceback_is_logged_once` (`handoff` logger), `test_fix_task_exception_is_in_comment_not_round_log`, and Category `"Branch moved"` in `test_core_flush_ci.py`.
