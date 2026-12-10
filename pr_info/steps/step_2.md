# Step 2 — Reopen migration, phase 1 texts and docs

Phase 1. See `pr_info/steps/summary.md`, section "1. vscodeclaude time rule".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only (step 1 is
> done): tests first, then code and docs, then mypy, ruff and the pytest unit tests of the changed
> modules. One commit.

## Goal
Remove the `last_active=False` override and the `clear_session_last_active` helper now that the hub
reopen passes `user_requested=True` and `update_session_pid(restarted_at=...)` clears
`inactive_since`. Bring all phase 1 texts and docs to the time rule.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `src/mcp_coder/workflows/vscodeclaude/sessions.py`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` (module docstring)
- `docs/coordinator-vscodeclaude.md` (bullet "Restart and delete wait one run")
- `docs/hub/data-inventory/session.md` ("confirming next run" ×3, `last_active` row, new
  `inactive_since` row, stale `assessment.py:512` / `:137` / `:187-206` refs → name the functions in
  `assessment.py` / `assessment_layers.py` instead of line numbers)
- Tests: `tests/workflows/vscodeclaude/test_session_reopen.py`,
  `tests/hub/core/actions/test_sessions_reopen.py`
- `vulture_whitelist.py`: remove an entry for `clear_session_last_active` if one exists.

## WHAT
```python
def reopen_copy(session: VSCodeClaudeSession, status: str | None) -> VSCodeClaudeSession
    # shallow copy; only the status override remains
```
- `clear_session_last_active` is deleted from `sessions.py`; its two calls in
  `reopen_closed_session` are removed (both branches already call `update_session_pid(...,
  restarted_at=...)` directly or through `restart_closed_sessions`, which clears the stamp).

## HOW
- `reopen_copy` docstring: the status override keeps a stale session from deciding DELETE; the time
  guard is skipped by the caller's `user_requested=True`.
- `reopen_refusal` docstring: replace "its confirmation guard turns every DELETE / RESTART into a SKIP
  on the first inactive run" with the time-guard wording.
- `reopen_closed_session` docstring: drop the "`last_active` baseline cleared" sentence; say the
  restart time (`restarted_at`) resets the inactivity timer.
- `__init__.py`: reword any "confirming next run" / "one run" text to the time rule.
- Docs (`coordinator-vscodeclaude.md`): "Restart and delete wait 5 minutes: a closed or stale session
  is restarted or deleted once it has been inactive for 5 minutes (`inactive_since`), however often
  `launch` runs; until then it shows `!! inactive less than 5 min, waiting before acting` and cleanup
  prints a `Skipping` line." Mention that this is the same in the hub and the CLI.

## ALGORITHM
```
reopen_copy(session, status):
    copy = session.copy()
    if status is not None: copy["status"] = status
    return copy
```

## DATA
No new data. `session.md` gains an `inactive_since` row: ISO 8601 UTC, sessions file, written by
`apply_assessments`, cleared by `apply_assessments` (active) and `update_session_pid(restarted_at=...)`,
read by `gather_signals` → `Transition.inactive_seconds` → time guard.

## Tests (write first)
- `test_session_reopen.py`: `reopen_copy` keeps `last_active` unchanged and overrides `status`;
  replace the three `"just went inactive, confirming next run"` literals with `CONFIRMING_REASON`;
  remove `test_clear_session_last_active_resets_only_that_session` and the monkeypatch of
  `clear_session_last_active`; add: a successful dirty reopen leaves no `inactive_since` in the store
  (via `update_session_pid`).
- `test_sessions_reopen.py`: replace the `copy["last_active"] is False` / `session["last_active"] is
  None` assertions with: the copy's `last_active` equals the stored value, and after reopen the stored
  session has no `inactive_since`.

## Checks
mypy, ruff, pytest (unit filter) on the changed test files; vulture is not required per change.
