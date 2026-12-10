# Step 6 — Split stamping from the audit write; audit only on change; grace-aware capacity

Phase 3, preparation. See `pr_info/steps/summary.md`, sections "1." (audit) and "3.".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6 only (steps 1–5 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit.

## Goal
`vscodeclaude_audit.json` keeps a fixed number of runs (`MAX_AUDIT_RUNS`), so a run block is appended
only when the run changed state: it acted (cleanup delete/removal, restart) or stamped/cleared an
`inactive_since`. The stamping is callable on its own (the reconciler in step 8 uses it).

The session capacity counts a session as occupied when it is active **or within
`LAUNCH_GRACE_SECONDS`**, in one vscodeclaude helper shared by the timer path (`run_launch_cycle`)
and the reconciler's requested path (step 8). A just-launched session can assess as inactive during
grace (the stored PID is the short-lived `cmd.exe`); a timer run that starts seconds after a
requested launch must not count it as free and launch past `max_sessions`.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/assessment.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` (`run_launch_cycle`)
- Tests: `tests/workflows/vscodeclaude/test_assessment_orchestration.py`, the `run_launch_cycle`
  tests (search `run_launch_cycle` under `tests/workflows/vscodeclaude/`).

## WHAT
```python
# assessment.py
def stamp_inactive_since(
    assessments: Mapping[str, SessionAssessment], *, exclude: Collection[str] = frozenset()
) -> bool:
    """Advance last_active/last_active_rule and write/clear inactive_since in one save.

    Folders in ``exclude`` (restarted in this run: their assessment predates the restart)
    are left untouched.

    Returns: whether any inactive_since was written or removed."""

def append_assessment_audit(
    assessments: Mapping[str, SessionAssessment], sessions: list[VSCodeClaudeSession]
) -> None:
    """Append one audit run block (records for sessions present in ``sessions``)."""

def apply_assessments(assessments, sessions, *, write_audit: bool,
                      exclude: Collection[str] = frozenset()) -> bool:
    """stamp_inactive_since(exclude=...), then the audit when write_audit or something was stamped.

    The audit still covers every assessment, excluded folders included.

    Returns: whether a stamp changed."""

def occupied_count(assessments: Mapping[str, SessionAssessment]) -> int:
    """Count the sessions holding a slot: active, or inactive but within launch grace.

    Returns: the number of occupied session slots."""
```

## HOW
- `stamp_inactive_since` contains the loop + `save_sessions` of today's `apply_assessments` (step 1
  logic). Save only when something changed in the store (last_active, rule or stamp) — avoids a
  sessions.json write on no-op runs; return value is only the stamp change.
- `append_assessment_audit` contains today's audit-record building + `append_run`.
- `apply_assessments` keeps its name and keyword (`write_audit`) so callers stay readable; the meaning
  becomes "the caller acted".
- `run_launch_cycle`: always pass the `deleted_by_retry` set to `cleanup_stale_sessions` (drop the
  "only with an outcomes sink" condition and its comment; update the call-shape test that asserts its
  absence). Compute `acted = bool(cleanup_result["deleted"]) or bool(deleted_by_retry) or
  bool(restarted)` from the `cleanup_stale_sessions` return value (a dry run deletes nothing) and pass
  `write_audit=acted`. HOLD-outcome and restart filtering keep using `deleted_by_retry` as today.
- `run_launch_cycle` also passes `exclude={s["folder"] for s in restarted}` to `apply_assessments`:
  the assessments were taken before the restart, so stamping them would write `inactive_since` again
  right after `update_session_pid(restarted_at=...)` cleared it ("restart clears `inactive_since`",
  summary and step 2). Compare folders as `_in_folders` does (as given or `str(Path(folder))`).
- `occupied_count(assessments)` = `sum(1 for a in assessments.values() if a.verdict.active or
  a.signals.within_grace)`.
- `run_launch_cycle`: `current_count = occupied_count(assessments) + len(restarted)` in place of
  `sum(... a.verdict.active ...) + len(restarted)`. `len(restarted)` stays: the assessments predate
  the restarts, and a RESTART decision needs ≥ `INACTIVE_CONFIRM_SECONDS` inactive (> grace), so a
  restarted session is never counted twice. Update the comment above it.

## ALGORITHM
```
stamp_inactive_since(assessments, exclude):
    store = load_sessions(); stamped = dirty = False
    for s in store["sessions"]: a = assessments.get(s["folder"])
        if a is None or s["folder"] in exclude (normalised): continue
        update last_active/rule (dirty if differs)
        if a.verdict.active and "inactive_since" in s: pop; stamped = dirty = True
        elif not a.verdict.active and not a.signals.within_grace and "inactive_since" not in s:
            s["inactive_since"] = now_iso; stamped = dirty = True
    if dirty: save_sessions(store)
    return stamped
```

## DATA
`apply_assessments` / `stamp_inactive_since` return `bool`.

## Tests (write first)
- `test_assessment_orchestration.py`:
  - `stamp_inactive_since` returns `True` when stamping, `True` when clearing, `False` when only
    `last_active` changed or nothing changed; no `save_sessions` call when nothing changed;
  - `apply_assessments(..., write_audit=False)` appends an audit run only when a stamp changed;
    `write_audit=True` always appends (adapt the existing double-call test at lines ~359–360);
  - `stamp_inactive_since(..., exclude={folder})` leaves that session unchanged (no stamp, no
    `last_active` advance) while the audit still records it.
- `run_launch_cycle` tests: a run that neither acts nor stamps appends no audit run; a run that
  restarts or deletes appends one; a session restarted in the cycle (assessed inactive outside
  grace before the restart) has no `inactive_since` in the store after the cycle;
  at `max_sessions` with one session counted only because it is inactive but within grace (plus
  active ones up to the limit), an eligible issue is **not** launched (capacity `skipped` outcome) —
  the timer-path over-launch guard; the same setup with the session outside grace launches.
- `test_assessment_orchestration.py`: `occupied_count` counts active and within-grace sessions only
  (parametrized: active, inactive within grace, inactive outside grace).

## Checks
mypy, ruff, pytest (unit filter) on the changed test files.
