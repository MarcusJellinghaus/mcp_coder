# Issue #2040: an issue can lose its status label after a dispatch

## Problem

`dispatch_workflow` swaps the status label with `remove_labels` + `add_labels` and checks
neither result. A failure in between leaves the issue with no status label (or two) and can
still log success and patch the issue cache.

## Design changes

1. **One atomic label update.** Dispatch uses `update_workflow_label` (as parking and
   PR-health do): one read, one PUT that replaces the labels. Label IDs are resolved before
   the Jenkins job starts. Its success line is logged at DEBUG.
2. **One failure result.** `DispatchResult.STARTED_LABEL_RATE_LIMITED` is renamed to
   `STARTED_LABEL_NOT_UPDATED` and covers a `False` result and a rate limit. The cycle, CLI
   exit code and hub react as they did to the rate limit.
3. **Duplicate-job guard.** While collecting work, the cycle drops an issue when its
   executor job already has a running build for the same config repo, issue and step. It uses
   the builds the capacity gate fetches for that job, so there is no extra Jenkins request.
   The dispatch loop and the re-check after each delay are not changed.

Accepted limit of the guard: a build for the same issue started by hand in the middle of a
cycle is not seen until the next run. The dispatch lock keeps other drivers out, and a cycle
dispatches each issue only once.

Not changed: the cache patch on `NOT_STARTED`, mcp-workspace.

## Files

No new source or test files.

| File | Step | Change |
|---|---|---|
| `src/mcp_coder/workflows/coordinator/core.py` | 1, 2 | atomic update, renamed result; `_workflow_label`, `_drop_running_issues` |
| `src/mcp_coder/workflows/coordinator/cycle.py` | 1, 2 | renamed result, comments; keep builds per job, call the filter |
| `src/mcp_coder/hub/core/cycles/launch_bot_records.py` | 1 | renamed result, docstring |
| `src/mcp_coder/jenkins_operations/executor.py` | 2 | `find_waiting_build` hands back the running builds |
| `tests/workflows/coordinator/test_core_dispatch.py` | 1 | |
| `tests/workflows/coordinator/test_cycle.py` | 1, 2 | |
| `tests/hub/core/cycles/test_launch_bot_records.py` | 1 | |
| `tests/cli/commands/coordinator/test_commands.py` | 1 | |
| `tests/cli/commands/coordinator/test_commands_trust_gate.py` | 1 | |
| `tests/cli/commands/coordinator/test_commands_output_lines.py` | 1 | |
| `tests/workflows/coordinator/test_core_eligibility.py` | 2 | |
| `tests/jenkins_operations/test_executor.py` | 2 | |
| `docs/hub/data-model.md` | 1, 2 | §5.2 |
| `docs/coordinator-vscodeclaude.md` | 1, 2 | "Coordinator partial dispatch" |
| `docs/hub/watch-contract.md` | 1 | WX-48 reason |
| `docs/repository-setup/jenkins.md` | 2 | guard, next to the capacity gate |

## Steps

1. [Atomic label update](step_1.md)
2. [Duplicate-job guard](step_2.md)
