# Step 2 — Orphans are removed only in cleanup, also in a dry run

Implements item 1 and decision 2 of #1996, plus the outdated texts in the code this step touches.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 (`_remove_workspace_file` in `cleanup.py`) is done.
> Write the tests first, then the code. Keep the change minimal. This step is one commit.

## Precondition

`cleanup_stale_sessions` and `cleanup_session` still have a `dry_run` parameter, and `run_launch_cycle` still has `cleanup: bool`. If #1587 has removed them on this branch, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` (comment only)
- Tests in `tests/workflows/vscodeclaude/`:
  - `test_cleanup.py`
  - `test_cleanup_outcomes.py`
  - `test_cleanup_session.py`
  - `test_session_restart_lifecycle.py`
  - `test_cycle_audit.py`
  - `test_session_restart_closed_sessions.py` (only if a test there expects restart to remove an orphan or record `removed_missing`)

## WHAT

`cleanup_session(...) -> CleanupKind | None`: the signature is unchanged. The `REMOVE_MISSING` branch now ignores `dry_run`.

`session_restart._skip_non_restart(session, assessment) -> bool`:
- The `outcomes` parameter goes.
- The `REMOVE_MISSING` branch goes, and with it the `remove_session` import.
- A `REMOVE_MISSING` session falls through to `action != RESTART` → skipped, like `SKIP` and `DELETE`.
- The zombie warning stays.

`restart_closed_sessions` still accepts `outcomes`. It is now used only for `restarted` outcomes, and step 4 removes it.

## HOW

`cleanup.py`, `REMOVE_MISSING` branch of `cleanup_session`:

```
_remove_workspace_file(workspace_base, Path(folder).name)   # guarded, also in a dry run
remove_session(folder)
print(f"Removed session (folder missing): {folder}")
record_outcome(outcomes, repo, issue, "removed_missing", "folder missing")
return "deleted"
```

- The `Would remove session (folder missing)` line goes.
- Remove the unguarded `workspace_file.exists()` / `unlink()` code.
- `cleanup_stale_sessions` is otherwise unchanged:
  - the `.to_be_deleted` retry and the orphan-folder warning stay off in a dry run
  - excluded repos keep their orphans

The audit needs no code change. `cleanup_result["deleted"]` now holds the orphan in a dry run too, so `acted` is already true.

Text updates:
- `cleanup.py`, the docstrings:
  - `cleanup_session`, `dry_run`: it affects only `DELETE`; `REMOVE_MISSING` acts in a dry run too.
  - `cleanup_session`, Returns: `"deleted"` for a delete or a `REMOVE_MISSING` removal, dry run included; `None` for a dry-run `DELETE` and for any other action.
  - `cleanup_stale_sessions`, `dry_run`: same as above; the retry and the orphan-folder scan run only without a dry run.
  - `cleanup_stale_sessions`, `outcomes`: drop "A dry-run REMOVE_MISSING records nothing, as restart removes that session"; `removed_missing` is recorded with and without a dry run.
- `session_restart.py`, `restart_closed_sessions` docstring: drop the `REMOVE_MISSING` bullet; `REMOVE_MISSING` joins the "SKIP / DELETE → skip (cleanup owns it)" line. Drop the `removed_missing` mention from the `outcomes` doc.
- `cycle.py`: the comment "(a dry run deletes nothing)" before `acted = …`. A dry run removes the records of missing folders; it deletes no folders.

## ALGORITHM

```
cleanup_session, REMOVE_MISSING (dry run or not):
    remove the leftover workspace file (warn on OSError)
    remove the session record
    print "Removed session (folder missing)"
    record removed_missing
    return "deleted"
```

## DATA

No new data structures. A dry-run result of `cleanup_stale_sessions` now lists orphans under `"deleted"`.

## TESTS

Write or flip first:
- `test_cleanup.py`: `test_cleanup_missing_dry_run_keeps_orphan_workspace_file` flips. In a dry run the orphan file is removed, the record removed and the folder listed under `"deleted"`. Rename the test to match.
- `test_cleanup_outcomes.py`: `test_dry_run_remove_missing_records_nothing` flips to one `removed_missing` outcome and `{"deleted": [folder], "skipped": []}`. `TestRemoveMissingOnceAcrossCleanupAndRestart` stays green unchanged, with one outcome in both parametrisations.
- `test_cleanup_session.py`:
  - `test_dry_run_remove_missing_returns_none` flips: `"deleted"`, file removed, record removed, one `removed_missing` outcome, `Removed session (folder missing)` printed.
  - New: a locked workspace file (unlink raises `PermissionError`) for `REMOVE_MISSING` → a warning is logged, the record is removed and the call returns `"deleted"`, in both a dry run and a real run.
- `test_session_restart_closed_sessions.py`: `TestRestartClosedSessionsOutcomes::test_records_restarted_and_removed_missing` changes. Restart now records only the `restarted` outcome; the `REMOVE_MISSING` session stays in the store and gets no `removed_missing` outcome. Rename the test to match.
- `test_session_restart_lifecycle.py`: `test_restart_closed_sessions_removes_orphans` flips. Restart keeps the `REMOVE_MISSING` session in the store, restarts nothing and records no outcome. Rename the test to match.
- `test_cycle_audit.py`, new test: "orphan removal writes an audit block". Run `run_launch_cycle(..., cleanup=False)` with the real `cleanup_stale_sessions`:
  - patch `cleanup.load_sessions` and `cleanup.remove_session` onto the in-memory store
  - one session assessed `REMOVE_MISSING`
  - assert one audit run block

Slow or integration tests that exercise this step: none.
