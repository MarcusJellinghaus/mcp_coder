# Step 4: Run review under the runtime; `review_abort` replaces `_fail`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`. Keep today's `run_review_workflow` / nested `body` structure. Update the review tests first (failure patch point, the formatter pre-flight test, the crash-path tests), then run `body` under `run_workflow` with `review_definition`, replace every `return _fail(...)` with `raise review_abort(...)`, remove `handoff._fail` and delete `test_handoff_fail.py`. Behaviour must stay identical apart from the deviations listed in the summary. Produce one commit.

## WHERE

- `src/mcp_coder/workflows/review/core.py`: entry point builds a `RunContext` and calls `run_workflow`; aborts instead of `_fail`.
- `src/mcp_coder/workflows/review/handoff.py`: delete `_fail`. Remove the imports that only `_fail` used: `WorkflowFailure`, `handle_workflow_failure`, and any others left unused.
- Delete `tests/workflows/review/test_handoff_fail.py` (`test_review_abort.py` covers it).
- Tests: see the Tests section below.

Not in this step: `steps.py`, splitting the script, moving `core.*` patch targets, the import contract. Both `# noqa: C901  # complexity baseline, #1888` comments stay (step 5 removes them).

## WHAT

No new functions. `run_review_workflow` keeps its signature. The nested `body` becomes the script passed to `run_workflow`:

```python
def body(_run: RunContext) -> int:  # noqa: C901  # complexity baseline, #1888
```

The parameter is unused here (the closure already holds everything). It keeps its closure locals (`supervisor_sid`, `pending_ci_note`, `pending_noop_note`, `last_verdict`, `pending_log`) and its `nonlocal` line.

## HOW

- Imports in `core.py`: `RunContext`, `run_workflow` from `mcp_coder.workflow_utils.runtime`; `review_definition` from `.definition`; `review_abort` from `.handoff`. Drop `run_guarded` and `_fail`.
- Each abort site:
  - `return _fail(config, project_dir, reason, ..., round_number=..., verdict=last_verdict, details=..., exc=exc)` becomes `raise review_abort(config, reason, round_number=..., verdict=last_verdict, details=..., exc=exc) from exc` (`from exc` only where an exception is caught).
  - Drop the `update_issue_labels`, `post_issue_comments` and `elapsed` arguments: the runtime owns them.
  - Drop the `phase.fail()` right before the abort: an abort escaping `log_phase` already ends the phase with `error`.
- The round-log writes and flushes before an abort stay inline and in the same order.
- The rounds-cap `ci` site: scoped flush with push as today, then `raise review_abort(config, "ci", round_number=REVIEW_MAX_ROUNDS, verdict=last_verdict)`.
- The dismiss path keeps `_set_label`, the end line, and `phase.fail()` on a label failure. The hand-off paths keep `return _route_to_human(...)`. These return ints, which `run_workflow` passes through.
- `core.py` must stay under 750 lines; the conversion makes it shorter (each `_fail` call loses three arguments).

## ALGORITHM

```
run_review_workflow:
  issue_number, base_branch = _resolve_context(config, project_dir); start_time = time.time()
  run_number = next_run_number(project_dir, config)
  def body(run) -> int: ... (today's body; aborts raise review_abort)
  run = RunContext(project_dir, issue_number, provider, mcp_config, settings_file,
                   update_issue_labels, post_issue_comments, start_time, review_definition(config))
  return run_workflow(run, body)
```

## DATA

- `body` always returns an `int` (0 or 1), so `run_workflow` returns it unchanged (the int rule).
- Aborts become rc 1 through the runtime; crashes go through the runtime's `run_guarded` net (general label, `## ❌ <Lane> Crashed`).
- Deviations 1 and 2 of the summary start with this step.

## Tests (update first)

- `conftest.py` `env`: `handoff.handle_workflow_failure` becomes `monkeypatch.setattr(failure_handling, "handle_workflow_failure", ...)`. Keep the attribute name `env.handle_workflow_failure`, so the existing assertions stay unchanged. All other patches (`core.*`, `after_steps.*`, `handoff.*`) stay.
- `test_core_formatter_preflight.py::test_formatter_config_error_fails_before_any_llm_call`: keep the `core.check_formatter_config` patch, drop the `core._fail` patch. Assert:
  - `env.handle_workflow_failure` was called once;
  - its `WorkflowFailure.category` is the lane's `general` label;
  - the comment contains `**Error:** No formatter declared: X`, `**Category:** General` and `**Stage:** Implementation Review`;
  - the reviewer never ran.
- `test_gates.py::TestGateWiredIntoCore`: `handoff.handle_workflow_failure` → `failure_handling.handle_workflow_failure`. The `core._resolve_context` patch stays valid.
- Crash-path tests in `test_core.py` and `test_core_failures.py` that patch `failure_handling.handle_workflow_failure` a second time: deliberate failures and crashes now share that patch point. Tell them apart by the comment title (`… Failed` vs. `… Crashed`), read from `call_args.args[1]`.
- Tests asserting keyword arguments of `handle_workflow_failure` now also see `issue_number=`.
- Delete `tests/workflows/review/test_handoff_fail.py`.
- Keep these assertions as they are: `test_exception_traceback_is_logged_once` (`handoff` logger), `test_fix_task_exception_is_in_comment_not_round_log`, Category `"Branch moved"` in `test_core_flush_ci.py`, and `test_impl_dismiss_logs_round_and_nested_phases`.
