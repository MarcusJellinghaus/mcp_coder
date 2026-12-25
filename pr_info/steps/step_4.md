# Step 4 — Share the launch with the dirty-folder reopen

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`).
Update the tests first, then make the dirty-folder path of
`reopen_closed_session` call `launch_session_window`. One commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `tests/workflows/vscodeclaude/test_session_reopen.py`
- `docs/hub/data-inventory/session.md` (line on the dirty reopen)

## WHAT

`reopen_closed_session` signature unchanged. Import
`launch_session_window` from `.session_restart` (next to `restart_closed_sessions`).
Remove the now unused imports (`launch_vscode`, `update_session_pid`,
`get_workspace_file_path`, `datetime`/`UTC`, `Path` if unused).

## HOW

Dirty path after the configured-repo check:

```
reason = launch_session_window(session)
if reason is not None: return ReopenResult(False, reason)
logger.info("Reopened dirty session for issue #%d as is", issue_number)
return ReopenResult(True, dirty_reopen_message(assessment.dirty_reason))
```

No git work, no file rewrite, no session reload. Update the module and
function docstrings where they describe the launch steps. In
`docs/hub/data-inventory/session.md`, say the dirty folder is opened with the
shared launch of `session_restart` (still `launch_vscode` + `update_session_pid`,
no git, session files not regenerated), and that a failed PID store gives a
failed result "window opened, session not saved".

## ALGORITHM

See HOW; no other logic.

## DATA

`ReopenResult(False, "window opened, session not saved")` when the PID store
fails (behaviour change: today the exception escapes). Other results unchanged:
`workspace file missing`, `launch failed: {e}`, the dirty message.

## TESTS

`tests/workflows/vscodeclaude/test_session_reopen.py`:

- `_FakeReopen`: patch `launch_vscode` and `update_session_pid` on the
  `session_restart` module instead of `session_reopen`; add a `pid_error:
  Exception | None = None` option raised by `update_pid`.
- `test_reopen_dirty_clears_inactive_since_in_the_store`: patch
  `session_restart.launch_vscode` instead of `session_reopen.launch_vscode`.
- New `test_reopen_dirty_pid_failure_reports_session_not_saved`: dirty folder
  with workspace file, `pid_error=OSError("store locked")` →
  `ReopenResult(False, "window opened, session not saved")`, one launch call,
  no restart call.
- Existing dirty-path tests keep their assertions (`launch failed: code not found`,
  `workspace file missing`, unconfigured repo refused).

Slow / integration tests: none.
