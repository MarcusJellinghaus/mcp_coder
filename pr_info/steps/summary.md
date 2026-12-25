# Summary — #1996: remove orphaned sessions only in cleanup, simplify the restart results

Step 3 of epic #1993 ("the assessment decides, restart only executes"). Base branch: `epic/session-restart`.

## Goal

Restart only restarts. Callers get one list of results instead of a return value plus three lists they pass in.

## Architectural / design changes

### Before

```
cleanup  -> DELETE, SKIP; REMOVE_MISSING only with --cleanup (dry run: prints "Would remove", records nothing)
restart  -> REMOVE_MISSING (removes the record, keeps the .code-workspace file), RESTART
            results: return value + `restarted` list + `outcomes` sink + `skip_reasons` dict
```

### After

```
cleanup  -> DELETE, SKIP, REMOVE_MISSING (also in a dry run; the .to_be_deleted retry stays --cleanup only)
restart  -> RESTART only
            results: list[RestartResult], one per session tried (restarted or skipped)
callers  -> derive outcomes and skip reasons from the results
```

1. **Orphan removal has one owner: cleanup.** `cleanup_session` handles `REMOVE_MISSING` in a dry run too. It returns `"deleted"`, so the run counts as acting and writes an audit block. `session_restart.py` no longer removes sessions.
2. **One guarded workspace-file removal.** A private helper in `cleanup.py` unlinks `<workspace_base>/<folder>.code-workspace` and logs a warning on `OSError`. Two places use it:
   - the `REMOVE_MISSING` branch: a locked file no longer aborts the cycle, and the record still goes (decision 2)
   - `delete_session_folder`: the file is also removed when the folder was already gone before the call (decision 7)
3. **`RestartResult` replaces `_RestartResult`.** It is the public `RestartResult(folder, session, skip_reason)`: `session` is set when the session restarted, `skip_reason` when it was skipped.
   - `restart_closed_sessions(assessments, cached_issues_by_repo, results=None) -> list[RestartResult]`
   - It fills the optional caller-owned `results` in place and returns it (decision 1).
   - Only `cycle.py` passes `results`: a rate limit raises partway, and the sessions restarted before it must not be lost.
4. **Shared helper `record_restarted(outcomes, results)`** in `session_restart.py`. It records one `restarted` outcome per restarted result (decision 4) and is used by `cycle.py` and `hub/core/cycles/interactive_ops.py`. The reopen records none, as today.
5. **Restart phase helper in `cycle.py`.** `_restart_phase(...)` owns the `results` list.
   - It catches the exception, records the outcomes and fills `restart_skip_reasons`.
   - It then returns `(restarted sessions, exception or None)`.
   - `run_launch_cycle` passes the exception to `rate_limit_or_raise`, so outcomes and skip reasons are recorded before a non-rate-limit error is re-raised.
   - `run_launch_cycle` keeps its `outcomes` and `restart_skip_reasons` parameters (decision 3), so `interactive_launch.py` does not change.
6. **"Multi-branch" skip reason.** The restart branch check uses `lookup_branch_status`:
   - `ambiguous` → `"Multi-branch"`
   - `not_found` or a lookup error → `"No branch"`

### Behaviour changes without `--cleanup` (all intended)

- `Would remove session (folder missing): …` becomes `Removed session (folder missing): …`. Restart's own INFO line goes.
- The leftover `.code-workspace` file of an orphan is deleted too.
- Orphans are also removed after a rate limit in the cache build or the assessment (cleanup is disk-only and always runs).
- Removing an orphan counts as acting: the run writes an audit block.

## Files

Modified, source:
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `src/mcp_coder/hub/core/cycles/interactive_ops.py`

Modified, docs:
- `docs/coordinator-vscodeclaude.md`
- `docs/hub/data-inventory/session.md`
- `docs/hub/data-model.md`
- `docs/cli-reference.md`

Modified, tests (`tests/workflows/vscodeclaude/` unless noted):
- `test_cleanup.py`, `test_cleanup_retry.py`, `test_cleanup_outcomes.py`, `test_cleanup_session.py`
- `test_cycle.py`, `test_cycle_audit.py`, `test_cycle_hub.py`, `test_cycle_outcomes.py`
- `test_session_reopen.py`, `test_session_restart_prepare.py`, `test_session_restart_skip_reasons.py`, `test_rate_limit_reraise.py`
- `test_session_restart_closed_sessions.py`, `test_session_restart_lifecycle.py`, `test_session_restart_branch_integration.py`, `test_session_restart_issue_status.py`, `test_closed_issues_integration.py`
- `test_session_restart_prepare_branch.py`
- `tests/cli/commands/coordinator/test_vscodeclaude_rate_limit.py`
- `tests/hub/core/cycles/test_interactive_reconcile.py`

No files are created or deleted, apart from these plan files.

## Steps

| Step | What | Commit |
|------|------|--------|
| 1 | Guarded workspace-file removal; `delete_session_folder` removes the file also when the folder was already gone | 1 |
| 2 | Orphans removed only in cleanup, also in a dry run; restart stops removing them | 1 |
| 3 | "Multi-branch" for an ambiguous branch lookup | 1 |
| 4 | `RestartResult` list replaces `restarted` / `outcomes` / `skip_reasons`; adapt the callers | 1 |
| 5 | Docs match the behaviour | 1 |

## Constraints to keep in mind (from the issue)

- A rate limit partway must not lose the sessions already restarted, which is why the caller owns the list.
- Outcomes and skip reasons are recorded before `rate_limit_or_raise` runs.
- The cycle's restart phase reads its own `results` list, not the return value: several tests mock restart with `return_value=[]`.
- An orphan gets exactly one `removed_missing` outcome per run, with and without `--cleanup`.
- Restart skips never become `skipped` outcomes in the hub's timer run; they go only to `restart_skip_reasons`.
- The hub's `_restart` records its own single `skipped` outcome; `record_restarted` records only `restarted`.
- `cycle.py` passes `outcomes` to cleanup only when it is set (`test_none_keeps_cli_call_shapes`).
- Restart keeps the zombie warning. Zombies, holds and other non-restart decisions produce no result.
- "Window opened, session not saved" stays a failure. A lookup error stays "No branch".
- Repos excluded from cleanup keep their orphans.
- No new `noqa: C901`.
- `launch` output stays the same, except for the changes listed above.
