# Step 4: Hub texts announce no delete or restart that won't happen

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`, then implement step 4 of
> issue #2046 (section "2. Fallback": Hub texts). Write the tests first, then the code.

## WHERE

- `src/mcp_coder/hub/core/assess/session_action.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `interactive_session.py` (`decision_lines`, `FIVE_MINUTE_RULE`): already correct through
  `decision_after_wait`; add tests, change code only if one fails
- Tests: `tests/hub/core/assess/test_next_action*.py`, `test_interactive_session.py`,
  `tests/workflows/vscodeclaude/test_session_reopen.py`, `tests/hub/session_fixtures.py`

## WHAT

```python
CANT_CHECK_WHY = "can't check for an open window — no automatic delete or restart"
CANT_CHECK_SUPERSEDED_WHY = (
    "can't check for an open window — remove the folder by right-click after closing VS Code"
)
```

## HOW / ALGORITHM

In `session_action`:

```
held = a.signals.windows_uncheckable
auto = on and not held
deletable = would_delete(a with windows_uncheckable=False)   # dataclasses.replace
deletable: auto -> _removal_text; elif not reopenable -> "remove folder (right-click)"
_closed_stale_action(a, auto, ...)
reopenable: auto -> "reopens automatically"; else "double-click Session to reopen"
closed row, folder present, on and held: draft.why.append(CANT_CHECK_WHY)
```

- `_superseded_action`: "; folder is then removed" only when `auto`. Launch off keeps
  `SUPERSEDED_OFF_WHY`; on and held adds `CANT_CHECK_SUPERSEDED_WHY`.
- `_new_problem_action`: no `NEW_PROBLEM_CLOSE` when held.
- `_folder_gone_action` is unchanged (`REMOVE_MISSING` works everywhere).
- `reopen_refusal`: unassigned and held reads `unassigned — remove folder (right-click)`.

## DATA

Held rows: Turn = me, no yellow attention.

## TESTS

For a held session: closed issue, stale clean, eligible closed, superseded active, new
problem, unassigned refusal, tooltip `Decision: keep — can't check for an open window`
without `FIVE_MINUTE_RULE`. Not held: existing tests unchanged. Integration tests: none.
