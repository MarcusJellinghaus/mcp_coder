# Step 5 — Extract `cleanup_session`; make two cycle helpers public

Phase 3, preparation. See `pr_info/steps/summary.md`, section "3. Interactive reconciler".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5 only (steps 1–4 are
> done). This is a refactoring without behaviour change: tests first for the new function, then the
> extraction, then mypy, ruff and the pytest unit tests of the changed modules. One commit.

## Goal
A per-folder cleanup the reconciler can call without the `.to_be_deleted` retry loop (a one-entry
`cleanup_stale_sessions` call is unsafe: `_retry_to_be_deleted` walks every queued entry), and public
names for the two private `cycle.py` helpers the reconciler reuses.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`
- Tests: `tests/workflows/vscodeclaude/test_cleanup.py`, tests referencing `_split_enabled` /
  `_record_hold_outcomes` (search `tests/`).

## WHAT
```python
# cleanup.py
CleanupKind = Literal["deleted", "skipped"]

def cleanup_session(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment,
    workspace_base: str,
    *,
    dry_run: bool = False,
    log_level: int | None = None,
    outcomes: list[LaunchOutcome] | None = None,
    retried: Collection[str] = frozenset(),
) -> CleanupKind | None:
    """Act on one stale session's decision (DELETE / REMOVE_MISSING / SKIP); no retry loop."""

# cycle.py — rename (use mcp__mcp-tools-py__rename_symbol so references follow)
_split_enabled        -> split_enabled
_record_hold_outcomes -> record_hold_outcomes
```

## HOW
- Move the body of the `for session, assessment in stale_sessions:` loop of `cleanup_stale_sessions`
  into `cleanup_session` unchanged (prints, log line, `record_outcome` calls, `retried` check).
  The loop becomes: `kind = cleanup_session(...)`; `if kind is not None:
  result[kind].append(session["folder"])`.
- `cleanup_session` returns `"deleted"` for a real delete or a REMOVE_MISSING removal, `"skipped"` for
  SKIP or a failed delete, `None` for the dry-run cases and for any other action (it never acts on
  RESTART/HOLD/KEEP_ACTIVE — callers filter, as `get_stale_sessions` does).
- Rename the two helpers with `rename_symbol`; update their docstrings only if they mention
  "private".

## ALGORITHM
```
action = assessment.decision.action
if action == DELETE:         dry_run → print+would_delete, None; else delete_session_folder → "deleted"/"skipped"
elif action == REMOVE_MISSING: dry_run → print, None; else unlink workspace file, remove_session → "deleted"
elif action == SKIP:         log + print + skipped outcome (unless retried) → "skipped"
else:                        None
```

## DATA
`CleanupKind | None` as above; `cleanup_stale_sessions` keeps returning
`{"deleted": [...], "skipped": [...]}`.

## Tests (write first)
- `test_cleanup.py`: `cleanup_session` for DELETE (deleted + outcome), failed DELETE (queued,
  "skipped"), REMOVE_MISSING, SKIP (warn line + outcome), dry-run DELETE (`None`, `would_delete`),
  RESTART (`None`, no side effect), and that it never touches `.to_be_deleted` entries of other
  folders.
- Existing `cleanup_stale_sessions` and cycle tests stay green unchanged (apart from renamed imports).

## Checks
mypy, ruff, pytest (unit filter) on `tests/workflows/vscodeclaude/test_cleanup.py` and the cycle
tests.
