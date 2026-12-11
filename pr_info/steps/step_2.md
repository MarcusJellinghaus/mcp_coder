# Step 2 — Per-request check lines and session file line (INFO)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only, test
> first: (a) `_run_all_checks` in `src/mcp_coder/workflows/rebase_checks.py` runs the bound
> requests one by one via `run_request` and logs one INFO line per request with status, one-line
> summary and duration; (b) `_prompt_in_session` in `src/mcp_coder/workflows/rebase_session.py`
> logs the stored session file path at INFO. Adapt `tests/workflows/rebase/test_checks.py` and
> extend `tests/workflows/rebase/test_session.py`. Run mypy, ruff and the unit tests of the
> changed modules. One commit: `feat(rebase): log each check request and session file at INFO`.

## WHERE

- `src/mcp_coder/workflows/rebase_checks.py`
- `src/mcp_coder/workflows/rebase_session.py`
- `tests/workflows/rebase/test_checks.py`, `tests/workflows/rebase/test_session.py`

## WHAT

`_run_all_checks(project_dir: Path, automated: bool = False) -> tuple[set[FailureKey], FixTexts]`
— signature and return value unchanged.

## HOW

- `rebase_checks.py`: import `run_request` instead of `run_binding` from
  `mcp_coder.utils.toolkit_runner`; `import time`; import `format_elapsed_time` from
  `mcp_coder.workflow_utils.failure_handling`.
- The per-request line replaces today's separate `"%s skipped: %s"` line; its text still contains
  `"<request> skipped: <summary>"` for a skipped result.
- `rebase_session.py`: keep the return value of `store_session(...)` (it returns the file path)
  and log `logger.info("Rebase session %s saved: %s", step_name, path)` inside the existing `try`.

## ALGORITHM (`_run_all_checks`)

```
entry = "rebase_automated" if automated else "rebase"
try: loaded = load_toolkit(project_dir); requests = loaded.config.bindings[entry]
except Exception as exc: raise CheckRunError(f"toolkit: {exc}") from exc
for request in requests:
    started = time.monotonic(); result = run_request(loaded, project_dir, request)
    logger.info("%s %s: %s (%s)", request, result.status, one_line(result.summary),
                format_elapsed_time(time.monotonic() - started))
    if result.status == "error": raise CheckRunError(f"{request}: {result.summary}")
    ... keys / texts exactly as today
```

`one_line(summary)`: `" ".join(summary.split())` (inline, no new helper module).

## DATA

Example INFO lines: `test@unattended ok: 5210 passed (9m 40s)`,
`test@standard skipped: no tests (0s)`, `check@standard findings: 3 issues (1m 2s)`.

## Tests (write first)

`test_checks.py`:
- Replace the `run_binding` patch (`_RUN`) with a `run_request` patch
  (`mcp_coder.workflows.rebase_checks.run_request`) whose `side_effect` returns the results in
  order; the `load_toolkit` mock returns a `MagicMock` with
  `config.bindings = {"rebase": [...requests], "rebase_automated": [...requests]}`. Keep the helper
  signatures `_run_with` / `_run_full` taking `list[tuple[str, ActionResult]]`.
- `test_entry_follows_automated`: assert the requests passed to `run_request` are those of the
  selected entry.
- New: one INFO line per request, containing request, status and summary (match with `in`, not
  the duration).
- Keep: skipped line contains `"test@standard skipped: no tests"`; error raises naming the request;
  toolkit load failure raises `CheckRunError("toolkit: ...")`; `test_real_toolkit_failing_test`
  unchanged.

`test_session.py`: new test — with `store_session` patched to return `"/x/session.json"`, an INFO
record contains `/x/session.json`.
