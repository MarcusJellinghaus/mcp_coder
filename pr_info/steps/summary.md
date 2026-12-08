# Summary — #1614: check branch-status CLI uses mcp-workspace polling

## Goal

`mcp-coder check branch-status` stops running its own CI wait (`_wait_for_ci_completion`) and its inline `--wait-for-pr` loop. All waiting goes through upstream `poll_branch_status(...) -> BranchStatusPollResult(report, wait_context)` from `mcp_workspace.checks.branch_status_polling`. Guards, gates, exit codes and output stay as they are, except for the deliberate behaviour changes listed in issue #1614.

## Architectural / design changes

| Before | After |
|---|---|
| CLI owns a sync CI poll loop (`_wait_for_ci_completion`, `time.sleep(15)`) and a sync PR poll loop (`PullRequestManager`, `time.sleep(20)`) | CLI owns no poll loop; it calls the async upstream `poll_branch_status` via `asyncio.run` |
| A CI wait is followed by a separate `collect_branch_status` call | The poller returns the final report; the CLI reuses it (no second collection after a wait) |
| PR result held in the locals `pr_number` / `pr_url` / `pr_found` | PR result read from `report.pr_found` / `pr_number` / `pr_url` and mapped to an exit code by a pure helper |
| No `Wait:` line | The CI wait's `WaitContext` goes to the formatter → `Wait:` line (human and `--llm-truncate`) |
| Progress inline in the CI loop | A separate async ticker (`_ci_heartbeat`) runs beside the poll and is cancelled when the poll returns |

Unchanged:
- Guards and their order: detached HEAD, then token, then remote tracking branch.
- The no-wait path still calls `collect_branch_status` directly and makes the same formatter call (no `wait_context`).
- `_exit_code`, `assess_ci`, the `--fix` path and `_run_auto_fixes`.

### Control flow (after)

```
guards (unchanged) ─┬─ --wait-for-pr: pr_timeout==0 → 1
                    │                 asyncio.run(poll_branch_status(pr_timeout=N, ci_timeout=0))
                    │                 _pr_wait_outcome → return 1/2, or continue with report
                    ├─ ci_timeout>0 and token: asyncio.run(_poll_ci(...)) → report + wait_context
                    └─ else, if no report yet: collect_branch_status(project_dir)
format (wait_context only when not None) → CI hint → undeterminable → --fix → _exit_code
```

### New private helpers in `cli/commands/check_branch_status.py`

- `_pr_wait_outcome(result, branch, pr_timeout) -> int | None`: pure function. Maps a PR poll result to an exit code (1/2), or to `None` (continue), and logs one line.
- `async _ci_heartbeat(ci_timeout) -> None`: logs "Still waiting for CI... (Ns elapsed)" every `_HEARTBEAT_INTERVAL` (60 s) and stops before `ci_timeout`.
- `async _poll_ci(project_dir, ci_timeout, llm_mode) -> BranchStatusPollResult`: logs the start line and runs the ticker (both human mode only) around `poll_branch_status(ci_timeout=…, pr_timeout=0)`. The ticker is cancelled in `finally`.

### KISS decisions

- Two `asyncio.run` calls, PR then CI, with the pure mapping helper between them. No shared coroutine.
- The heartbeat interval is a module constant; tests patch `asyncio.sleep` (allowed by the issue).
- `wait_context=` is passed only when it is not `None`. The PR-only path and the poller-skipped CI wait render exactly like the no-wait path, so `TestReportFormatterWiring` stays unchanged.
- Upstream polling behaviour (3-error budget, stale runs, <15 s timeouts) is not re-tested here. CLI tests feed `BranchStatusPollResult` values through a patched poller.

## Files

| File | Change |
|---|---|
| `src/mcp_coder/checks/branch_status.py` | Modify: re-export `poll_branch_status`, `BranchStatusPollResult` |
| `src/mcp_coder/cli/commands/check_branch_status.py` | Modify: delete `_wait_for_ci_completion` and the PR loop; add `_pr_wait_outcome`, `_ci_heartbeat`, `_poll_ci`; rewire `execute_check_branch_status`; update imports |
| `tests/cli/commands/test_check_branch_status_ci_waiting.py` | Rewrite against the patched poller; add ticker / `_poll_ci` tests |
| `tests/cli/commands/test_check_branch_status_pr_waiting.py` | Rewrite the PR polling tests against the patched poller; add `_pr_wait_outcome` unit tests |
| `tests/cli/commands/test_check_branch_status.py` | Update the 3 wait-related no-token tests (patch the poller instead of the removed names) |
| `docs/cli-reference.md` | Modify the `check branch-status` section |

No new modules, packages or folders. No `.importlinter` or tach change: the edge `mcp_coder.checks.branch_status -> mcp_workspace` already exists. `tests/cli/commands/test_check_branch_status_exit_code.py` stays unchanged.

## Steps

1. [step_1.md](./step_1.md): shim, CLI rewiring onto `poll_branch_status`, tests (one commit).
2. [step_2.md](./step_2.md): `docs/cli-reference.md` update (one commit).
