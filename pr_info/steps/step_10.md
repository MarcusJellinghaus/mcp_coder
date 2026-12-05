# Step 10 — Cleanup outcome emitters and the retry dedupe

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 10** as described in `pr_info/steps/step_10.md`. Write the tests in the new `tests/workflows/vscodeclaude/test_cleanup_outcomes.py` first, then add the `outcomes` keyword to `cleanup_stale_sessions` and `_retry_to_be_deleted`. The cleanup return value stays unchanged. Run all checks. One commit.

## Goal

Cleanup records its actions into the caller-owned `outcomes` list (type from step 9). There is exactly one emitter per action, also when a queued `.to_be_deleted` folder is retried and its session reaches the stale pass in the same run.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`: `outcomes` keyword on `cleanup_stale_sessions` and `_retry_to_be_deleted`; `_retry_to_be_deleted` returns the folders it deleted
- `tests/workflows/vscodeclaude/test_cleanup_outcomes.py`: new; holds every test of this step, including the two cleanup + restart REMOVE_MISSING tests (`test_cleanup.py` is already ~613 lines and step 8 adds to it, so it must stay under the 750-line limit)

## WHAT

```python
cleanup_stale_sessions(..., *, exclude_repos=frozenset(), log_level=None, outcomes=None) -> dict[str, list[str]]   # unchanged return
_retry_to_be_deleted(workspace_base, assessments, exclude_repos=frozenset(), outcomes=None) -> set[str]   # retried-deleted folder paths
```

## HOW: emitters in this step

| Action | Emitter | Kind, reason |
|---|---|---|
| REMOVE_MISSING | `cleanup_stale_sessions`, non-dry-run REMOVE_MISSING branch. With `cleanup=True` cleanup removes the session first, so restart (step 9 emitter) never sees it; with `cleanup=False` only restart removes it. | `removed_missing`, `"folder missing"` |
| Delete | cleanup DELETE branch, `delete_session_folder` returns True, **unless** the folder is in the set returned by `_retry_to_be_deleted` | `deleted`, decision reason |
| Retried delete | `_retry_to_be_deleted` on success, only when the queued folder still has a session | `deleted`, `"queued delete retried"` |
| Failed delete | cleanup DELETE branch, `delete_session_folder` returns False | `skipped`, `"delete failed (queued)"` |
| Dry-run delete | cleanup DELETE branch with `dry_run` ("Add --cleanup to delete") | `would_delete`, decision reason |
| SKIP | cleanup SKIP branch only | `skipped`, decision reason |

Dry-run REMOVE_MISSING ("Would remove session") records nothing, because restart emits for it.

**Why the retry dedupe exists:** a queued folder keeps its session, because a failed delete leaves it tracked. Its DELETE assessment then reaches the stale pass after the retry has already removed the folder. `delete_session_folder` returns True for the gone folder, so without the dedupe the same session would record `deleted` twice.

`_retry_to_be_deleted` loads `by_name` (step 7) when `exclude_repos or outcomes is not None`, and returns the folder paths (`str(folder_path)`) it deleted. The return value is used only for the dedupe, and the cleanup return value is unchanged.

## Tests (write first)

`cleanup_stale_sessions`, real logic on `tmp_path` as the existing cleanup tests (with `get_sessions_file_path` patched):

- non-dry-run DELETE → `deleted`; failed delete → `skipped` "delete failed (queued)"; REMOVE_MISSING → `removed_missing`; SKIP → `skipped` with the reason;
- dry run: DELETE → `would_delete`, REMOVE_MISSING → nothing;
- a queued folder with a session, retried successfully → exactly one `deleted`, including when its DELETE assessment also reaches the stale pass;
- a queued folder with no session left → nothing recorded;
- return dicts unchanged.

REMOVE_MISSING once per session across cleanup and restart (real `cleanup_stale_sessions` and real `restart_closed_sessions`, one shared `outcomes` list, sessions file on `tmp_path`; one session whose folder does not exist, assessment `make_assessment(folder, action=SessionAction.REMOVE_MISSING)`; patch restart's `_get_configured_repos` and `get_ignore_labels` so no config or GitHub is read):

- `cleanup_stale_sessions(..., dry_run=False, outcomes=outcomes)` then `restart_closed_sessions(assessments, cached_issues_by_repo={}, outcomes=outcomes)` → exactly one `removed_missing` outcome for that session (from cleanup; restart re-reads the store and no longer sees it).
- `cleanup=False` path: `cleanup_stale_sessions(..., dry_run=True, outcomes=outcomes)` then the same restart call → exactly one `removed_missing` outcome, emitted by restart.

## DATA

`list[LaunchOutcome]`, owned by the caller and appended in place. `_retry_to_be_deleted` returns `set[str]`.
