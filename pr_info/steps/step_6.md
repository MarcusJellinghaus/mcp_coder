# Step 6: Wire the silent check into detection

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`, then implement step 6 of
> issue #2046 (silent check in every snapshot, time stamps, `.to_be_deleted` on macOS).
> Write the tests first, then the code. Asking VS Code is step 7: until then a
> "possibly open" session stays held.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/`: `types.py`, `detection.py`, `assessment.py`
- Tests: `test_detection.py`, `test_assessment_stamping.py`, `test_cleanup_retry.py`,
  `_detection_helpers.py`, `conftest.py` in `tests/workflows/vscodeclaude/`

## WHAT

```python
# DetectionSignals:   window_check: WindowCheck | None = None
# DetectionSnapshot:  open_workspaces: OpenWorkspaces | None = None
def windows_uncheckable(window_check: WindowCheck | None = None) -> bool
def queued_folder_deletable(workspace_file: Path) -> bool
```

## HOW

- `capture_detection_snapshot` scans only when `platform.system() == "Darwin"`
  (not "no win32gui").
- `gather_signals`: workspace file is
  `get_workspace_file_path(str(folder.parent), folder.name)`.
- Add `window_check` to `_flatten` and `_log_assessment`.

## ALGORITHM

```
windows_uncheckable = not HAS_WIN32GUI and window_check != "closed"   # step 7 narrows it
queued_folder_deletable:
    HAS_WIN32GUI -> True
    Darwin -> check_window(scan_open_workspaces(), file) == "closed"
    else False
stamp_inactive_since: window_check == "cant_tell" and not active -> skip the session
```
Linux (`window_check is None`) keeps stamping.

## TESTS

- macOS `closed`: DELETE / RESTART follow the existing rules after the 5-minute guard.
- macOS `possibly_open` and `cant_tell`: held.
- Stamps: unchanged for closed `cant_tell`; written on Linux; cleared for an active one.
- Retry on macOS: deleted only on `closed`, with and without assessment.
- No scan off macOS. Capture tests patch `scan_open_workspaces`.
- Integration tests: none.
