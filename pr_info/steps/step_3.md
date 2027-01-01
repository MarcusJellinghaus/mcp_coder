# Step 3: Fallback in the queued-delete retry and Force-delete

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`, then implement step 3 of
> issue #2046 (section "2. Fallback": the `.to_be_deleted` retry and Force-delete). Write
> the tests first, then the code.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `detection.py`, `cleanup.py`
- `src/mcp_coder/hub/core/actions/sessions.py`
- Tests: `tests/workflows/vscodeclaude/test_cleanup_retry.py`, `test_cleanup.py`,
  `test_soft_delete.py`; `tests/hub/core/actions/test_sessions.py`

## WHAT

```python
# detection.py
def queued_folder_deletable(workspace_file: Path) -> bool:   # HAS_WIN32GUI
# cleanup.py
def delete_session_folder(session, workspace_base, *, queue_on_failure: bool = True) -> bool
```

## HOW

- `_retry_to_be_deleted`: call `queued_folder_deletable(get_workspace_file_path(...))`
  **after** the "folder gone, drop entry" branch, for entries with and without an
  assessment. The existing active and `guard_reason` checks stay.
- `_delete_run`: `queue_on_failure = not assessment.signals.windows_uncheckable`.
- Update the docstrings of both functions.

## ALGORITHM

```
active -> spare; folder gone -> drop
if not queued_folder_deletable(ws_file): log, keep queued
if assessed and guard_reason(...): keep queued
delete
```

## DATA

Failed Force-delete without queueing: `ActionResult(ok=False, message="could not delete
<folder> — close what holds it, then Force-delete again")`.

## TESTS

- Not checkable: retry deletes nothing, with and without assessment; a gone folder's entry
  is still dropped.
- Checkable: unchanged. Existing retry tests must pin
  `cleanup.queued_folder_deletable`.
- Force-delete goes ahead for a closed session; a failed one is not queued when not
  checkable, and is queued otherwise.
- Integration tests: none.
