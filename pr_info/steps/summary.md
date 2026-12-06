# Summary — Coordinator: dispatch lock and park-at-01b gate (#1570)

Part of epic #1561, step G6. Two changes inside `workflows/coordinator`, reached
through `run_dispatch_cycle`, so `mcp-coder coordinator` and the hub (#1575) share them:

1. **Park gate (D-23 safety net, R-106, R-72)** — an issue at a label's `promotes_to`
   (today `status-02:awaiting-planning`) with an **open native blocker** and no ignore
   label is moved to that label's `promotes_to_when_blocked`
   (`status-01b:analysed-awaiting-blocker`) instead of being skipped. One INFO line per
   park (`coordinator: mcp_coder #518 has 2 open blockers → status-01b`), then the
   label is patched in the issue cache.
2. **Dispatch lock (R-63)** — every cycle holds `~/.mcp_coder/coordinator_dispatch.lock`
   (MW2's `file_lock`, `timeout=0`). A cycle that can't get it prints one line
   (`dispatch lock held by …`, absolute lock path) and exits 0. After the cycle's last
   Jenkins start the lock is held for `dispatch_delay_seconds` before release.

## Architectural / design changes

| Area | Change |
|---|---|
| Shim `mcp_coder.mcp_workspace` | Re-exports `file_lock`, `FileLockTimeout` (MW2, `mcp_workspace.utils.file_lock`). tach and import-linter already allow `workflows → mcp_coder.mcp_workspace`. |
| New `workflows/coordinator/dispatch_lock.py` | All lock mechanics in one module. `dispatch_lock(path, owner)` is a `@contextmanager` that **yields a `LockState(acquired, holder)`** instead of raising on a held lock. `FileLockTimeout` is caught by name only around the acquire (an `ExitStack` enter); any other `OSError` of the acquire / holder write becomes `DispatchLockError`. The cycle body is never inside these catches. Holder info is one JSON line `{owner, pid, started}` at the start of the lock file, truncated before release. |
| New `workflows/coordinator/park.py` | Pure selection `issues_to_park(issues, labels_config)` + write `park_issues(...)`. Selection reuses `ignore_reason(...) == BLOCKED_BY_DEPENDENCY`, which already encodes "no ignore label, open native blocker" (ignore label wins). Park target by reverse lookup over `get_promotions()`. `park_issues` returns parked issue numbers; it does not know `DispatchRecord` (no import cycle `core → park → cycle → core`). |
| `core.get_eligible_issues` | Optional `parked: list[ParkCandidate] \| None` sink, filled from the full direct-fetch list. Return types of `get_eligible_issues` / `_filter_eligible_issues` unchanged. |
| `cycle._collect_work` | Loads `labels_config` once; per repo with capacity computes park candidates once on all fetched issues (cache path) or via the sink (fallback), calls `park_issues`, appends `DispatchRecord("park", …, None)` to `records`. |
| `cycle.DispatchRecord` | Moved above `_collect_work`; `kind: Literal["dispatch", "park"]`, `result: DispatchResult \| None`. |
| `cycle` hold after last dispatch | `STARTED_LABEL_RATE_LIMITED` and the fail-fast `except` (a dispatch error after which a job may have started) no longer return early: they set `failed`, `pending` and break. One tail line after the `try/finally`: `if pending is not None: _wait(delay, stop)`. `_wait` already returns at once when `stop` is set; the tail is not reached while an exception propagates. |
| `cycle.run_dispatch_cycle` | New `owner: str = "coordinator"`. Wraps the existing body (renamed `_run_cycle`) in `with dispatch_lock(dispatch_lock_path(), owner) as lock:`; on `not lock.acquired` logs the skip line (OUTPUT) and returns `DispatchCycleResult(0, False, lock_skipped=True, holder=…)`; otherwise logs the lock path at INFO. Dispatch lock is the outermost lock. |
| `cycle.DispatchCycleResult` | New fields `lock_skipped: bool = False`, `holder: LockHolder \| None = None`. |
| CLI `execute_coordinator_run` | `lock_skipped` → exit 0 without the "Finished dispatching" line; `DispatchLockError` → ERROR line, exit 1. No broad `except OSError` anywhere (network errors keep exit 2). |
| Test conftests | Autouse fixture patches `mcp_coder.workflows.coordinator.cycle.dispatch_lock_path` to `tmp_path` in both coordinator conftests (needed for `-n auto` and a running coordinator). |

Not changed: dispatch order, trust gate, capacity gate, PR-health, `labels.json`, tach /
import-linter config.

## Files

Created:
- `src/mcp_coder/workflows/coordinator/dispatch_lock.py`
- `src/mcp_coder/workflows/coordinator/park.py`
- `tests/workflows/coordinator/test_dispatch_lock.py`
- `tests/workflows/coordinator/test_park.py`
- `tests/workflows/coordinator/test_cycle_park.py`
- `tests/workflows/coordinator/test_cycle_lock.py`
- `tests/cli/commands/coordinator/test_commands_dispatch_lock.py`

Modified:
- `src/mcp_coder/mcp_workspace.py` (shim exports)
- `src/mcp_coder/workflows/coordinator/core.py` (`parked` sink)
- `src/mcp_coder/workflows/coordinator/cycle.py` (park wiring, records, hold, lock, owner)
- `src/mcp_coder/workflows/coordinator/__init__.py` (export `LockHolder`)
- `src/mcp_coder/cli/commands/coordinator/commands.py` (skip / `DispatchLockError`)
- `tests/workflows/coordinator/conftest.py`, `tests/cli/commands/coordinator/conftest.py` (autouse lock-path fixture)
- `tests/workflows/coordinator/test_core_eligibility.py` (sink test)
- `tests/workflows/coordinator/test_cycle.py` (`TestHold`, step 5)
- `tests/cli/commands/coordinator/test_integration.py` (fallback assertion with `parked=`, step 4)
- `tests/cli/commands/coordinator/test_commands_capacity_gate.py` (hold: sleep after last dispatch, `TestDelayConfig`)
- `docs/coordinator-vscodeclaude.md` (park gate, lock, skip line)
- `docs/repository-setup/jenkins.md` (hold after last dispatch, lock path, same Windows user, exit code)

## Steps

1. Shim exports + `dispatch_lock.py` (lock module, unit tests).
2. `park.py` selection (`issues_to_park`) + `parked` sink on `get_eligible_issues`.
3. `park.py` write (`park_issues`).
4. Park wiring in `_collect_work`, `DispatchRecord` widening, park-gate docs.
5. Hold after the last dispatch (incl. `STARTED_LABEL_RATE_LIMITED`), test updates, delay docs.
6. Dispatch lock in `run_dispatch_cycle` (`owner`, skip result, autouse fixtures).
7. CLI handling (skip exit 0, `DispatchLockError` exit 1) + lock docs.

## Cross-cutting rules (apply to every step)

- `FileLockTimeout` is an `OSError`: catch it by name, only at the acquire. No broad
  `except OSError` around cycle code.
- No `.dispatch(` call syntax in new `src` code (`tests/icoder/test_self_invocation_guard.py`).
- `cycle.py` stays under 750 lines.
- Code comments / docstrings say what the code does and why, not which issue changed it.
- After each step: `run_format_code`, then pylint, mypy and the fast pytest run
  (`-n auto`, marker exclusions as in CLAUDE.md) must pass; step 7 also runs tach,
  lint-imports, vulture and ruff.
