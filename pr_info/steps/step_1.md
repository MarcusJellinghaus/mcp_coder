# Step 1 — Guarded workspace-file removal in `delete_session_folder`

Implements item 5 / decision 7 of #1996 and adds the helper that step 2 reuses for decision 2.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Keep the change minimal. This step is one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/cleanup.py`
- `tests/workflows/vscodeclaude/test_cleanup_retry.py` (holds the `delete_session_folder` tests)

## WHAT

New private helper in `cleanup.py`:

```python
def _remove_workspace_file(workspace_base: str, folder_name: str) -> None:
    """Delete the session's ``.code-workspace`` file; a failure is logged, not raised."""
```

`delete_session_folder(session, workspace_base) -> bool`: the signature is unchanged.

## HOW

- `_remove_workspace_file` takes over the `try: unlink(missing_ok=True) / except OSError: logger.warning(...)` block that `delete_session_folder` has today, with the same warning text `Failed to delete workspace file: %s`.
- In `delete_session_folder`, the call moves out of the `if folder_path.exists():` block. It runs whenever the folder is gone: just deleted, or already gone before the call.
- The lock veto stays: a failed folder delete still returns `False` before the file is touched, and the record stays.
- Update the docstring: the launcher file is removed once the folder is gone, whether this call deleted it or it was already gone.

## ALGORITHM

```
if folder exists:
    delete it; on failure -> log, queue in .to_be_deleted, return False
    log "Deleted folder"
_remove_workspace_file(workspace_base, folder_name)   # folder is gone either way
remove_session(folder)
return True
```

## DATA

No new data structures. The return value is unchanged.

## TESTS

Write first, in `tests/workflows/vscodeclaude/test_cleanup_retry.py`:
- Folder already gone, workspace file present → the file is removed, `remove_session` is called and the call returns `True`. This is the decision 7 case: today the file stays.
- Folder already gone, and unlinking the workspace file raises `PermissionError` → a warning is logged, the record is still removed and the call returns `True`.
- The existing tests stay green, in particular: a failed folder delete keeps the workspace file (`assert workspace_file.exists()`).

Slow or integration tests that exercise this step: none.
