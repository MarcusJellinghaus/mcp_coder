# Step 17: Coordinator — resolved level, dispatch / busy / end lines

## LLM prompt

Read `pr_info/steps/summary.md` (section "Coordinator"), then implement
`pr_info/steps/step_17.md`. Tests first
(`tests/cli/commands/coordinator/test_commands_output_lines.py`), then the code.
Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/cli/main.py` (`main`)
- `src/mcp_coder/cli/commands/coordinator/core.py` (`find_waiting_build`, `dispatch_workflow`)
- `src/mcp_coder/cli/commands/coordinator/commands.py` (`_collect_work`, `execute_coordinator_run`)
- New test: `tests/cli/commands/coordinator/test_commands_output_lines.py`
- Update: `tests/cli/test_main_coordinator.py`

## HOW

- `main.py`: after `log_level = _resolve_log_level(args)` add
  `args.log_level = log_level`, so `dispatch_workflow(..., log_level=args.log_level)`
  passes the resolved level (`INFO` for coordinator without `--log-level`)
  instead of `None`. `--dry-run` still overwrites it with
  `--log-level-coordinator` later in `_handle_coordinator_command`. Check other
  readers of `args.log_level` for a `None` check (search `args.log_level`).
- `core.find_waiting_build`: `Executor job '%s' busy: …` → OUTPUT. The
  `still unnamed after` WARNING stays.
- `core.dispatch_workflow`: `Successfully dispatched … workflow for issue #N: …`
  → `logger.log(OUTPUT, …)`, same text.
- `commands._collect_work`: remove the two `'=' * 80` lines; keep
  `Processing repository: …` at INFO.
- `commands.execute_coordinator_run`: count `started` (increment when
  `result is DispatchResult.STARTED`); the end line becomes
  `logger.log(OUTPUT, "Finished dispatching eligible issues: %d workflow(s) started", started)`.

## ALGORITHM

```
started = 0
for issue, repo in work:
    ...
    result = dispatch_workflow(...)
    if result is STARTED_LABEL_RATE_LIMITED: return 1
    if result is STARTED: pending = repo; started += 1
log OUTPUT f"Finished dispatching eligible issues: {started} workflow(s) started"
```

## DATA

Exit codes unchanged.

## Tests

- `tests/cli/test_main_coordinator.py`: the two `assert call_args.log_level is None`
  become `== "INFO"`.
- New test: `main()` with `coordinator run --repo x` (no `--log-level`) passes
  `"INFO"` to `execute_coordinator_run`; `dispatch_workflow` builds a command
  containing `--log-level INFO` (unit test on `dispatch_workflow` with
  `log_level="INFO"` exists in style in `test_core_dispatch.py`).
- `execute_coordinator_run` with two dispatches (one STARTED, one NOT_STARTED)
  → OUTPUT `Finished dispatching eligible issues: 1 workflow(s) started`.
- Successful dispatch → `Successfully dispatched …` at OUTPUT.
- Busy executor → `Executor job '…' busy: …` at OUTPUT.
- A run with nothing to dispatch (no busy executor, no PR-health escalation)
  → the only OUTPUT record is the end line; no `====` record at any level.
