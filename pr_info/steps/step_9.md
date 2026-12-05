# Step 9 — `LaunchOutcome` / `record_outcome`, launch and restart emitters

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 9** as described in `pr_info/steps/step_9.md`. Write the tests in `tests/workflows/vscodeclaude/test_session_launch_process_issues.py` and `test_session_restart_closed_sessions.py` first, then add `LaunchOutcome` / `record_outcome` and the `outcomes` keyword on `process_eligible_issues` and `restart_closed_sessions`. Return values stay unchanged. Run all checks. One commit.

## Goal

Launch interactive (#1572) logs one line per action and builds "why" lines from a caller-owned list of outcomes. This step adds the outcome type and the emitters in launch and restart. Cleanup follows in step 10, the cycle wiring in step 11.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py`: `LaunchOutcomeKind`, `LaunchOutcome`, `record_outcome`
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py`: `outcomes` keyword on `process_eligible_issues`
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`: `outcomes` keyword on `restart_closed_sessions`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py`: export `LaunchOutcome`, `LaunchOutcomeKind`
- `tests/workflows/vscodeclaude/test_session_launch_process_issues.py`, `tests/workflows/vscodeclaude/test_session_restart_closed_sessions.py`, plus a small `record_outcome` test in the existing types test module (or `tests/workflows/vscodeclaude/test_types.py`)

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
restart_closed_sessions(assessments, cached_issues_by_repo=None, restarted=None, outcomes=None)
process_eligible_issues(..., log_level=None, outcomes=None)
```

## HOW: emitters in this step

| Action | Emitter | Kind, reason |
|---|---|---|
| Launch | `process_eligible_issues`, after `started_sessions.append(session)` | `started`, issue status |
| Capacity, early return | `process_eligible_issues`, inside `if current_count >= max_sessions` (compute `get_repo_full_name(repo_config)` there only when `outcomes is not None`) | `skipped`, `issue=None`, `"at capacity (N/M)"` |
| Capacity, cut-off | `process_eligible_issues`, when `len(issues_to_start) > available_slots` | `skipped`, `issue=None`, `"at capacity: K eligible issue(s) not started"` |
| Restart | `restart_closed_sessions`, after `restarted.append(updated_session)` | `restarted`, session status |
| REMOVE_MISSING | `restart_closed_sessions`' REMOVE_MISSING branch (cleanup's branch follows in step 10) | `removed_missing`, `"folder missing"` |

Internal skips (no branch, dirty, closed, …) inside restart or launch record nothing.

## Tests (write first)

Per function, with real logic and collaborators patched as in the existing test modules:

- `record_outcome(None, ...)` is a no-op; with a list it appends one `LaunchOutcome` whose `at` is a `datetime` with `tzinfo`.
- `process_eligible_issues`: one `started` per launched issue, with `repo` in `owner/repo` form. One repo-level `skipped` (`issue is None`) on the early return. One on the cut-off (3 eligible, 1 slot), not one per issue. The return value is unchanged.
- `restart_closed_sessions`: one `restarted` per relaunch, and one `removed_missing` for a REMOVE_MISSING session. The return value is unchanged.

## DATA

`list[LaunchOutcome]`, owned by the caller and appended in place.
