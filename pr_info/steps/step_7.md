# Step 7: vscodeclaude holds natively blocked sessions (`SessionAction.HOLD`)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`). Implement step 7 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy, lint-imports and `check_file_size`. Fix until all pass. Produce exactly one
> commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py` (`SessionAction`)
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` (`decide`)
- `src/mcp_coder/workflows/vscodeclaude/status.py` (`ACTION_DISPLAY`)
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py` (`get_stale_sessions`, docstrings)
- `tests/workflows/vscodeclaude/test_assessment_hold.py` (new; `decide()` tests only)
- `tests/workflows/vscodeclaude/test_status_display.py` (`ACTION_DISPLAY` test)
- `tests/workflows/vscodeclaude/test_cleanup_get_stale_sessions.py` (`get_stale_sessions` test)
- `tests/workflows/vscodeclaude/test_cleanup.py` (`cleanup_stale_sessions` test)
- `tests/workflows/vscodeclaude/test_session_restart_issue_status.py` (restart test)

## WHAT

```python
class SessionAction(StrEnum):
    ...
    HOLD = "hold"  # eligible but blocked by an open native dependency: kept, not restarted
```

- `decide(verdict, issue_state, transition, git_status, directory_empty) -> Decision`: after the
  guard, a RESTART for `issue_state.dependency_blocked` becomes
  `Decision(SessionAction.HOLD, BLOCKED_BY_DEPENDENCY, destructive=False)`. Update its docstring.
  `_decide_unguarded` is not touched.
- `ACTION_DISPLAY[SessionAction.HOLD] = "Blocked (dependency)"`. Required: the status table
  indexes `ACTION_DISPLAY` directly (KeyError otherwise).
- `get_stale_sessions`: skip HOLD next to RESTART (its caller's `else` branch assumes SKIP and
  warns; cleanup also runs as a dry run on every vscodeclaude run). Update both docstrings
  (`get_stale_sessions`, `cleanup_stale_sessions`) to name HOLD.

## HOW

- `assessment.py`: import `BLOCKED_BY_DEPENDENCY` from `...workflow_utils.issue_helpers`
  (same import line as `has_open_blocker` from step 6).
- `session_restart.py` needs no change: it only proceeds on RESTART.
- Session limit needs no change: the count is active plus restarted sessions; HOLD is neither.
- When the blocker closes, the next run's assessment yields RESTART again and VSCode reopens.

## ALGORITHM

```python
decision = _decide_unguarded(...)
if decision.action not in (SessionAction.DELETE, SessionAction.RESTART):
    return decision
reason = guard_reason(verdict, transition, decision.action)
if reason is not None:
    return Decision(action=SessionAction.SKIP, reason=reason, destructive=False)
if decision.action == SessionAction.RESTART and issue_state.dependency_blocked:
    return Decision(action=SessionAction.HOLD, reason=BLOCKED_BY_DEPENDENCY, destructive=False)
return decision
```

`get_stale_sessions`: `if assessment.decision.action in (SessionAction.RESTART, SessionAction.HOLD): continue`

## DATA

HOLD decision: `Decision(action=SessionAction.HOLD, reason="blocked by dependency",
destructive=False)`; audit `decision.action == "hold"`.

## TESTS (written first)

Test files mirror the source modules: `decide()` tests in `test_assessment_hold.py`, the
display test in `test_status_display.py`, the `get_stale_sessions` test in
`test_cleanup_get_stale_sessions.py`, the `cleanup_stale_sessions` test in `test_cleanup.py`, the restart test in
`test_session_restart_issue_status.py`.

`decide()` (in `test_assessment_hold.py`; use the `tests.workflows.vscodeclaude.conftest`
helpers `make_inactive`, `make_active`, `make_issue_facts`, `assess_issue_state`, `NO_FLIP`,
`make_transition`; no imports from `test_cleanup.py`):
1. Inactive, clean, eligible, `dependency_blocked=True`, `NO_FLIP` → HOLD, reason
   `"blocked by dependency"`, not destructive.
2. Same with `make_transition(None)` and `make_transition(True)` → SKIP with `CONFIRMING_REASON`
   (guard unchanged).
3. `dependency_blocked=True` plus each of: `is_blocked=True, blocked_label="blocked"`,
   `is_stale=True`, `is_closed=True`, `is_unassigned=True` → DELETE (clean folder, `NO_FLIP`).
   The label case's reason is `"blocked (label: blocked)"`.
4. `dependency_blocked=True` and: active verdict → KEEP_ACTIVE; git `"Dirty"` → SKIP `"dirty"`;
   git `"Missing"` → REMOVE_MISSING; active + `"Missing"` → INVESTIGATE_ZOMBIE; ineligible with
   `"No Git"` on a non-empty folder → SKIP unverified.
5. `dependency_blocked=False` → RESTART (unchanged).
6. End to end over `BLOCKER_CASES`: `_issue_facts` (as in step 6, `is_session_stale` patched to
   False) → `assess_issue_state` → `decide(make_inactive(), state, NO_FLIP, "Clean", False)`.
   Expected action: DELETE when `extra_labels`, else HOLD when `reason` is
   `BLOCKED_BY_DEPENDENCY`, else RESTART.

Display (in `test_status_display.py`):
7. `ACTION_DISPLAY[SessionAction.HOLD] == "Blocked (dependency)"`, and every `SessionAction`
   except SKIP has an `ACTION_DISPLAY` entry.

Cleanup filter (in `test_cleanup_get_stale_sessions.py`, next to the existing RESTART-skip case,
using the `_assessment`, `_patch_sessions_file`, `_session` helpers it already imports):
8. `get_stale_sessions` with an inactive HOLD assessment returns `[]`.

Cleanup (in `test_cleanup.py`, using its own `_assessment`, `_patch_sessions_file`, `_session`
helpers):
9. `cleanup_stale_sessions(workspace_base, {folder: hold}, dry_run=True)` and `dry_run=False`:
   the folder still exists, nothing is printed with `[WARN]` (capsys), no WARNING record (caplog),
   and the result's `deleted` / `skipped` lists are empty.

Restart (in `test_session_restart_issue_status.py`, reusing that file's setup):
10. `restart_closed_sessions` with a HOLD assessment (`make_assessment(folder,
    action=SessionAction.HOLD)`) and an eligible cached issue returns `[]`, so a HOLD session never
    reaches the `restarted` list that the session limit counts.

## Commit message

`feat(vscodeclaude): hold sessions blocked by an open dependency`
