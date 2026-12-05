# Step 9 — `outcomes` sink (`LaunchOutcome`) and hub docs

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 9** as described in `pr_info/steps/step_9.md`. Write `tests/workflows/vscodeclaude/test_cycle_outcomes.py` and the per-function tests first, then add `LaunchOutcome` / `record_outcome` and the `outcomes` keyword. Return values of the deciding functions stay unchanged. Update the two hub docs. Run all checks. One commit.

## Goal

Launch interactive (#1572) logs one line per action and builds "why" lines from a caller-owned list of outcomes. Outcomes recorded before a rate limit survive the raise because the caller owns the list. There is exactly one emitter per action.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py`: `LaunchOutcomeKind`, `LaunchOutcome`, `record_outcome`
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`, `cleanup.py`, `session_restart.py`, `session_launch.py`: `outcomes` keyword
- `src/mcp_coder/workflows/vscodeclaude/__init__.py`: export `LaunchOutcome`, `LaunchOutcomeKind`
- `tests/workflows/vscodeclaude/test_cycle_outcomes.py`: new, plus tests in `test_cleanup.py` / `test_cleanup_retry.py`, `test_session_restart_closed_sessions.py`, `test_session_launch_process_issues.py`
- `docs/hub/data-model.md` §4.8, `docs/hub/data-inventory/session.md`

## WHAT

```python
# types.py
LaunchOutcomeKind = Literal["started", "restarted", "deleted", "would_delete", "removed_missing", "skipped"]

class LaunchOutcome(NamedTuple):
    """One action (or deliberate non-action) of the launch cycle."""
    repo: str            # full name, owner/repo
    issue: int | None    # None for repo-level outcomes (capacity)
    kind: LaunchOutcomeKind
    reason: str
    at: datetime         # UTC, stamped when recorded

def record_outcome(outcomes: list[LaunchOutcome] | None, repo: str, issue: int | None,
                   kind: LaunchOutcomeKind, reason: str) -> None:
    """Append a LaunchOutcome stamped now (UTC); no-op when outcomes is None."""

# signatures gain `outcomes: list[LaunchOutcome] | None = None` (keyword):
run_launch_cycle(..., log_level=None, outcomes=None)
cleanup_stale_sessions(..., log_level=None, outcomes=None)
_retry_to_be_deleted(workspace_base, assessments, exclude_repos=frozenset(), outcomes=None) -> set[str]   # retried-deleted folder paths
restart_closed_sessions(assessments, cached_issues_by_repo=None, restarted=None, outcomes=None)
process_eligible_issues(..., log_level=None, outcomes=None)
_launch_for_repos(..., outcomes=None)
```

## HOW: one emitter per action

| Action | Emitter | Kind, reason |
|---|---|---|
| Launch | `process_eligible_issues`, after `started_sessions.append(session)` | `started`, issue status |
| Capacity, early return | `process_eligible_issues`, inside `if current_count >= max_sessions` (compute `get_repo_full_name(repo_config)` there only when `outcomes is not None`) | `skipped`, `issue=None`, `"at capacity (N/M)"` |
| Capacity, cut-off | `process_eligible_issues`, when `len(issues_to_start) > available_slots` | `skipped`, `issue=None`, `"at capacity: K eligible issue(s) not started"` |
| Restart | `restart_closed_sessions`, after `restarted.append(updated_session)` | `restarted`, session status |
| REMOVE_MISSING | `cleanup_stale_sessions`, non-dry-run REMOVE_MISSING branch, **and** `restart_closed_sessions`' REMOVE_MISSING branch. With `cleanup=True` cleanup removes the session first, so restart never sees it; with `cleanup=False` only restart removes it. | `removed_missing`, `"folder missing"` |
| Delete | cleanup DELETE branch, `delete_session_folder` returns True, **unless** the folder is in the set returned by `_retry_to_be_deleted` | `deleted`, decision reason |
| Retried delete | `_retry_to_be_deleted` on success, only when the queued folder still has a session | `deleted`, `"queued delete retried"` |
| Failed delete | cleanup DELETE branch, `delete_session_folder` returns False | `skipped`, `"delete failed (queued)"` |
| Dry-run delete | cleanup DELETE branch with `dry_run` ("Add --cleanup to delete") | `would_delete`, decision reason |
| SKIP | cleanup SKIP branch only | `skipped`, decision reason |
| HOLD | `run_launch_cycle`, from the assessments, sessions not in `exclude` | `skipped`, decision reason |

Dry-run REMOVE_MISSING ("Would remove session") records nothing, because restart emits for it. Internal skips (no branch, dirty, closed, …) inside restart or launch record nothing.

**Why the retry dedupe exists:** a queued folder keeps its session, because a failed delete leaves it tracked. Its DELETE assessment then reaches the stale pass after the retry has already removed the folder. `delete_session_folder` returns True for the gone folder, so without the dedupe the same session would record `deleted` twice.

`_retry_to_be_deleted` loads `by_name` (step 7) when `exclude_repos or outcomes is not None`, and returns the folder paths (`str(folder_path)`) it deleted. The return value is used only for the dedupe, and the cleanup return value is unchanged.

## ALGORITHM (cycle)

```
run_launch_cycle(..., outcomes=None):
    after assessments are built: for s in sessions_list: a = assessments.get(s["folder"])
        if a and a.decision.action == HOLD and s["repo"] not in exclude: record_outcome(outcomes, s["repo"], s["issue_number"], "skipped", a.decision.reason)
    pass outcomes=outcomes to cleanup_stale_sessions, restart_closed_sessions, _launch_for_repos -> process_eligible_issues
    (only when not None, keeping the CLI call shapes)
```

## Tests (write first)

Per function, with real logic and collaborators patched as in the existing test modules:

- `process_eligible_issues`: one `started` per launched issue. One repo-level `skipped` (`issue is None`) on the early return. One on the cut-off (3 eligible, 1 slot), not one per issue. The return value is unchanged.
- `restart_closed_sessions`: one `restarted` per relaunch, and one `removed_missing` for a REMOVE_MISSING session.
- `cleanup_stale_sessions`:
  - non-dry-run DELETE → `deleted`; failed delete → `skipped` "delete failed (queued)"; REMOVE_MISSING → `removed_missing`; SKIP → `skipped` with the reason;
  - dry run: DELETE → `would_delete`, REMOVE_MISSING → nothing;
  - a queued folder with a session, retried successfully → exactly one `deleted`, including when its DELETE assessment also reaches the stale pass;
  - a queued folder with no session left → nothing recorded;
  - return dicts unchanged.

`test_cycle_outcomes.py` (collaborators mocked on `cycle`, except where noted):

- A HOLD session of an enabled repo → one `skipped` outcome; a HOLD session of a disabled repo (`enabled_repos`) → none.
- `outcomes` is passed through to cleanup, restart and `process_eligible_issues`.
- Rate limit: the `process_eligible_issues` mock records an outcome into the received list, then raises `_rest_rate_limit()` (own copy in this file). The cycle raises, and the caller's list still holds the outcome.
- Every outcome has `at` set (a `datetime` with `tzinfo`) and `repo` in `owner/repo` form.
- With `outcomes=None`, the CLI path passes no `outcomes` keyword to the mocks.

## Docs

- `docs/hub/data-model.md` §4.8, `LaunchOutcome` row:
  - Type: `(repo, issue \| None, kind, reason, at)`, with kinds `started | restarted | deleted | would_delete | removed_missing | skipped`.
  - Source: the caller-owned `outcomes` list passed to G2's `run_launch_cycle(..., outcomes=...)`, filled by the deciding functions, one emitter per action; outcomes recorded before a rate limit survive the raise.
  - HOLD and capacity are `skipped`; capacity is repo-level (`issue=None`).
  - Replace the mention of `LaunchCycleResult.outcomes`.
- `docs/hub/data-inventory/session.md`:
  - `launch_outcome` row: same correction (no `LaunchCycleResult.outcomes`; it is the `outcomes` sink, with the kinds).
  - `session_capacity` row: G2's `LaunchCycleResult` carries `current_count` / `max_sessions`.
  - Line 3 status sentence ("G2 has not landed …"): drop it or replace it with the delivered names.

## DATA

`list[LaunchOutcome]`, owned by the caller and appended in place.
