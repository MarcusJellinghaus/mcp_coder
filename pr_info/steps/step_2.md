# Step 2: Hold DELETE and RESTART where windows can't be checked (decisions)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`, then implement step 2 of
> issue #2046 (section "2. Fallback": Guard, Order, New signal). Write the tests first,
> then the code. The queued-delete retry, Force-delete and hub texts are later steps.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `types.py`, `detection.py`,
  `assessment_layers.py`, `assessment.py`
- Tests: `test_assessment_layers_decide.py`, `test_detection.py`, `test_types.py`,
  `conftest.py` in `tests/workflows/vscodeclaude/`; existing tests under `tests/` that now
  fail

## WHAT

```python
# types.py, DetectionSignals
windows_uncheckable: bool = False
# detection.py
def windows_uncheckable() -> bool:          # not HAS_WIN32GUI
# assessment_layers.py
CANT_CHECK_REASON = "can't check for an open window"
def guard_reason(verdict, transition, action, *, skip_time_guard: bool = False) -> str | None
def decide(verdict, issue_state, transition, git_status, directory_empty, *,
           user_requested: bool = False, skip_time_guard: bool = False,
           windows_uncheckable: bool = False) -> Decision
```

## HOW

- `gather_signals` sets the field from `windows_uncheckable()`.
- `assess_session(user_requested=...)` passes it as both `user_requested` and
  `skip_time_guard`, plus `signals.windows_uncheckable`.
- `decision_after_wait` passes `skip_time_guard=True` and the signal, **not**
  `user_requested`, so `would_delete` is False for a held delete.
- Add the field to `_flatten` and `_log_assessment`.

## ALGORITHM (`decide`, after the unknown-facts and no-status-label checks)

```
waited = skip_time_guard or (inactive_seconds is not None and >= INACTIVE_CONFIRM_SECONDS)
hold_wins = action == RESTART and issue_state.dependency_blocked and waited
if windows_uncheckable and not hold_wins and (action == DELETE or not user_requested):
    return SKIP(CANT_CHECK_REASON)
... existing guard_reason, then HOLD
```

## DATA

`Decision(SKIP, CANT_CHECK_REASON, destructive=False)`.

## TESTS

- DELETE held before and after 5 min, also with `user_requested`.
- RESTART held; passes with `user_requested`.
- Blocked RESTART: held reason before 5 min, HOLD after.
- `decision_after_wait` / `would_delete` announce nothing while held.
- `gather_signals`: True without win32gui; False with it, also when window enumeration
  failed.
- CI has no win32gui, so existing tests that expect DELETE or RESTART through
  `gather_signals` must pin checkable windows. Add one fixture that monkeypatches
  `detection.windows_uncheckable` with `lambda *_: False` and use it only where needed.
  Do not set `HAS_WIN32GUI=True` for this: the real capture would then call `win32gui`.
- Integration tests: none.
