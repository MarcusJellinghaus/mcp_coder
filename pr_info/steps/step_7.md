# Step 7 — CLI handling of the lock, and lock docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_7.md`). TDD: write the tests first, then the code. Run
> `run_format_code`, pylint, mypy, ruff, tach, lint-imports, vulture and the fast pytest
> run; all must pass. One commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/commands.py` — modify `execute_coordinator_run`
- `tests/cli/commands/coordinator/test_commands_dispatch_lock.py` — create
- `docs/coordinator-vscodeclaude.md` — lock + skip line
- `docs/repository-setup/jenkins.md` — lock path, same Windows user, exit code

## WHAT

`execute_coordinator_run(args) -> int` — signature unchanged.

## HOW

- Import `DispatchLockError` from `....workflows.coordinator.dispatch_lock`.
- After `run_dispatch_cycle(...)`:
  `if result.lock_skipped: return 0` before the `failed` check (no "Finished dispatching" line).
- New handler after `except JenkinsError`, before `except ValueError` / `except Exception`:
  `except DispatchLockError as e: logger.error("%s", e); return 1`.
- No `except OSError` anywhere: other errors keep today's paths (generic → re-raise →
  `main` exit 2).

## ALGORITHM

```
result = run_dispatch_cycle(...)
if result.lock_skipped: return 0
if result.failed: return 1
log "Finished dispatching ..."; return 0
except DispatchLockError as e: logger.error("%s", e); return 1
```

## DATA

Exit codes: skip → 0; unopenable lock file → 1; unchanged otherwise.

## Tests (`test_commands_dispatch_lock.py`; patch `create_default_config`, `load_config`,
`get_jenkins_credentials`, `JenkinsClient` in `commands`; `_dispatch_lock_in_tmp` gives the path)

- Skip: inside `with dispatch_lock(path, "hub")`, `execute_coordinator_run(args)` → 0;
  caplog has the `dispatch lock held by hub` line with `str(path)` and no
  `Finished dispatching`; `get_job_url` not called.
- Unopenable: patch `mcp_coder.workflows.coordinator.cycle.dispatch_lock_path` to
  `<regular file>/coordinator_dispatch.lock` → returns 1, one ERROR record from
  `commands` containing the path, no traceback (`exc_info is None`).
- Normal run with no repos work: returns 0 and logs `Finished dispatching` (lock acquired).
- Network error keeps exit 2: the patched Jenkins client's `get_job_url` raises
  `requests.ConnectionError` (an `OSError` subclass) inside the cycle (not
  `get_all_cached_issues`: `_collect_work` turns that into the direct-fetch fallback) →
  `execute_coordinator_run` re-raises it through the generic `except Exception` handler
  (`pytest.raises(requests.ConnectionError)`; `main` maps that to exit 2), it does not
  return 1, and no ERROR record contains `dispatch lock`.

## Docs

`docs/coordinator-vscodeclaude.md`, in the park subsection or a new
`### Dispatch lock` next to it: every `mcp-coder coordinator` cycle (and the hub's) holds
`~/.mcp_coder/coordinator_dispatch.lock`; a cycle started while it is held prints only
`dispatch lock held by <owner> (pid N, since T), cycle skipped (lock file: <path>)` —
or `held by unknown` — and exits 0; a cycle that gets it logs the path at INFO; the lock
is released by the OS if the holder dies (no takeover of a live holder).

`docs/repository-setup/jenkins.md`:

- New `### Dispatch lock` under "Executor Capacity Gate": path, held for the whole cycle
  plus the delay after the last start, skip line + exit 0; the lock is shared only when the
  hub and the Jenkins agent running `coordinator --all` use the same `~/.mcp_coder` (same
  Windows user). Compare the lock path in the scheduled job's log with a local run; if
  they differ, "both" mode is unsafe — run only one of hub or scheduled job.
- "The Coordinator Is Fail-Fast" error-line list: add
  `Cannot use dispatch lock file <path>: ...` — the lock file could not be opened (exit 1).
