# Summary — #1994: split session restart into prepare / launch / result

Step 1 of epic #1993. Base branch: `epic/session-restart`.

## Goal

One function restarts one session and returns one result. The loop in
`restart_closed_sessions` only filters, calls and records. A failure before
the launch no longer opens VS Code.

## Architectural / design changes

### Before

`restart_closed_sessions` (`noqa: C901`, ~250 lines) does everything in one loop.
One `try` covers issue lookup, issue checks, status update, branch preparation
and the file rewrite. Its handler logs "Failed to regenerate files" for every
error and then **falls through to the launch**. `session_reopen.py` repeats the
workspace check, launch, PID update and error text for dirty folders.

### After

```
restart_closed_sessions(...)              # signature unchanged
  run = _RestartRun(...)                  # run-wide data in one place
  try:
    for session in store:
      if _skip_non_restart(...): continue # no assessment / active / zombie / missing / not RESTART
      result = _restart_session(session, run)
      record result -> restarted + outcomes, or skip_reasons
  finally:
    save every branch cache (one per repo)

_restart_session(session, run) -> _RestartResult
  reason = _prepare_restart(session, run)      # repo configured, issue, status, branch, files
  reason = reason or launch_session_window(session)
  reload stored session -> "window opened, session not saved" when missing
```

New pieces, all in `session_restart.py` (existing tests patch
`...session_restart.<name>`, so the helpers stay in this module):

| Piece | Kind | Purpose |
|---|---|---|
| `_RestartRun` | `@dataclass` | configured repos, labels, the caller's issue cache, branch caches; `branch_cache(repo)` loads on first use |
| `_RestartResult` | `NamedTuple` | `session` (restarted) or `skip_reason` |
| `_skip_non_restart` | function | filtering: no assessment, active / zombie warning, `REMOVE_MISSING` removal + outcome, non-RESTART |
| `_restart_issue` / `_fetch_missing_issue` | functions | issue lookup (cache, else fetch + write-back) and issue checks (fetch failed, closed, status, on hold). #1995 removes exactly these |
| `_prepare_restart` | function | repo check, issue helper, status update, branch, session files; returns a skip reason or `None` |
| `launch_session_window` | public function | workspace file check, `launch_vscode`, `update_session_pid`; returns a failure reason or `None`. Shared with the dirty-folder reopen |
| `_stored_session` | function | reload of one session from the store, `None` when absent |
| `_restart_session` | function | prepare → launch → reload → result |

### No launch after a failed step: one `try` with a step label

`_prepare_restart` keeps a single `try`. A `step` variable names the step that
is running; the one handler re-raises rate limits, logs a warning naming the
step, and returns `f"{step}: {e}"`. The fetch inside `_fetch_missing_issue`
keeps its own `try` and the existing reason `issue fetch failed`.

| Unexpected error in | Skip reason |
|---|---|
| issue fetch | `issue fetch failed` |
| status update | `status update failed: {e}` |
| branch cache load, `_prepare_restart_branch` | `branch check failed: {e}` |
| file rewrite | `session files not updated: {e}` |
| anything else, e.g. an issue check | `restart preparation failed: {e}` |
| window opened, PID store or reload failed | `window opened, session not saved` |
| rate limit | re-raised, unchanged |

Existing reasons (`repo … not in config`, `issue closed`, `status … needs no
session`, `on hold: …`, `branch check: …`, `workspace file missing`,
`launch failed: {e}`) stay unchanged.

### Kept as is

- Signature of `restart_closed_sessions`; callers `cycle.py`,
  `session_reopen.py`, `hub/core/cycles/interactive_ops.py` are unchanged.
- Fetched issues are written back into the caller's `cached_issues_by_repo`.
- Status is stored before the branch check (code comment explains why).
- A `False` from `update_session_status` stays ignored.
- Workspace file check comes after the file rewrite.
- Dirty-folder reopen: no git work, no file rewrite, no session reload.

## Files

Modified:

- `src/mcp_coder/workflows/vscodeclaude/session_restart.py` — restructure, fix, shared launch
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py` — dirty path uses `launch_session_window`
- `tests/workflows/vscodeclaude/test_session_restart_skip_reasons.py` — cache-miss and no-assessment tests
- `tests/workflows/vscodeclaude/test_session_reopen.py` — new patch targets, PID-failure test
- `docs/hub/data-inventory/session.md` — dirty reopen uses the shared launch

Created:

- `tests/workflows/vscodeclaude/test_session_restart_prepare.py` — one test per failure row, rate limit per step, status-before-branch, "not saved"

## Steps

1. Tests on the unchanged code (cache miss, no assessment).
2. Restructure into run / prepare / launch / result, fall-through kept; `noqa: C901` removed.
3. Fix the fall-through; step-labelled skip reasons; "window opened, session not saved" on restart.
4. Share the launch with the dirty-folder reopen.
