# Step 8: Force-delete on macOS

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`, then implement step 8 of
> issue #2046 (section "1", "Force-delete on macOS"). Write the tests first, then the code.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `assessment_layers.py`, `assessment.py`
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/actions/sessions.py`
- Tests: `tests/hub/core/assess/test_interactive_session.py`,
  `tests/hub/core/actions/test_sessions.py`, `test_assessment_window_asking.py`

## WHAT

```python
def only_remembered_window(signals: DetectionSignals) -> bool
# window_remembered and not (setup_match or pid_alive or cmdline_match)
class WindowAsker: __init__(..., force: bool = False)
# force: wants() = window_check == "possibly_open" and not verdict.active
```

## HOW

- `can_delete`: inactive **or** `only_remembered_window(signals)`.
- `_delete_run`: `forget(folder)` (drops the answer and the waits), then
  `build_assessments([session], ..., window_asker=WindowAsker(force=True))`.

## ALGORITHM

```
forget(folder); assessment = build with force asker
if active: window_remembered -> "window is open — not deleted"
           else -> existing "session is active again — not deleted"
else delete_session_folder(queue_on_failure=not signals.windows_uncheckable)
```
"Not listed" and "can't tell" both delete.

## DATA

`ActionResult`, refreshing the sessions source as today.

## TESTS

- Offered for a remembered-only session; not offered with a running setup process.
- Right after the window closed (not listed) -> deleted.
- Listed -> refused. Can't tell -> deleted; a failure is not queued.
- Asks despite a fresh answer or wait; a running setup process refuses without asking.
- Integration tests: none.
