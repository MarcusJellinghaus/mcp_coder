# Step 2 — The hub shows the dirty reason

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) of issue #1661, §4 hub side. Step 1 is done: `SessionAssessment.dirty_reason`, `DIRTY_REASON_TEXT` and `dirty_reopen_message` exist. Write the tests first, then the code. Run format, mypy, ruff, and pytest with the unit filter on the test files below. Make one commit.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/actions/sessions.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py` — remove the `DIRTY_REOPEN_MESSAGE` constant
- Tests:
  - `tests/hub/core/assess/test_interactive_session.py`
  - `tests/hub/core/actions/test_sessions.py`
  - `tests/hub/core/actions/test_sessions_reopen.py`
  - `tests/hub/core/columns/test_session.py` (if it asserts the Git line)
  - `tests/workflows/vscodeclaude/test_session_reopen.py` (drop the constant's import)

## WHAT

`SessionCell` gets a new field, with a default so the existing constructors keep working:
```python
dirty_reason: str | None = None
"""The single live session's dirty reason (``"uncommitted"`` / ``"unpushed"`` / ``"stash"``)."""
```
`InteractiveSessionContributor.contribute` sets it to `sole.assessment.dirty_reason if sole else None`.

`_session_lines`: the Git line becomes `Git: Dirty (unpushed commits)` when the part's assessment has a `dirty_reason`, using `DIRTY_REASON_TEXT`. It stays unchanged otherwise.

`actions/sessions.py`:
```python
_LOSS_TEXT = {
    "uncommitted": "Uncommitted changes will be lost.",
    "unpushed": "Unpushed commits will be lost.",
    "stash": "Stashed changes will be lost.",
}
```
- `_delete_confirm`, for `cell.git == "Dirty"`: append `_LOSS_TEXT.get(cell.dirty_reason or "uncommitted", _LOSS_TEXT["uncommitted"])`.
- `_open_confirm`, reopen of a dirty folder: append `dirty_reopen_message(cell.dirty_reason)`. This replaces the import of `DIRTY_REOPEN_MESSAGE`.

`session_reopen.py`: delete `DIRTY_REOPEN_MESSAGE`. Nothing imports it any more. Use `find_references` to confirm.

## DATA
- The confirm texts keep their line structure. Only the last warning line depends on the reason.
- The uncommitted wording is unchanged, so `"Uncommitted changes will be lost."` still holds for the existing test.

## Tests
- `test_interactive_session.py`: a sole Dirty session with `dirty_reason="stash"` gives `cell.dirty_reason == "stash"`, and `lines` contains `Git: Dirty (stashed changes)`. A clean session gives `Git: Clean`, unchanged.
- `test_sessions.py`: the delete confirm for `dirty_reason="unpushed"` ends with `Unpushed commits will be lost.`; for `None` it ends with the uncommitted text.
- `test_sessions_reopen.py`: the reopen confirm for a dirty cell with `"unpushed"` contains `dirty_reopen_message("unpushed")`.
