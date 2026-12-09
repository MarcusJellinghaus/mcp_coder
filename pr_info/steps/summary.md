# Summary — Don't leave an empty faulthandler crash log for every run (#1651)

## Problem

`enable_crash_logging()` (`src/mcp_coder/utils/crash_logging.py`) opens
`logs/faulthandler/crash_<command>_<timestamp>_<pid>.log` at the start of every
workflow command (create-plan, create-pr, fix-ci, fix-conflict, implement,
review-plan, review-implementation). The file stays empty unless the process
crashes, but it is never removed: every executor build archives one, real crash
logs are hard to spot, and local `logs/faulthandler/` grows without bound.

The CLI command unit tests make it worse: ~30 tests call the real function,
writing empty crash logs to `\test\project\logs\faulthandler\` (drive root on
Windows) or the repo's own `logs/faulthandler/`, and leaving the pytest worker's
faulthandler pointed at that file.

## Design changes

- **Cleanup at interpreter exit.** A new private `_cleanup()` in
  `crash_logging.py` is registered with `atexit` once, when a new crash log file
  is created. It runs on every exit that runs atexit handlers (clean exit,
  `sys.exit(1)`, unhandled exception):
  1. `faulthandler.disable()` — must come before closing, otherwise
     faulthandler keeps pointing at a closed file.
  2. Close the handle — must come before deleting (deleting an open file fails
     with `PermissionError` on Windows).
  3. Delete the file if it is empty; ignore `OSError`. A file with content (a
     real crash or a logged Windows exception) is kept.
  4. Re-enable faulthandler on `sys.__stderr__` (try/except) so late crashes
     stay visible, like `cli/main.py` does. `sys.__stderr__`, not `sys.stderr`,
     which pytest may replace.
  5. Clear the module state.
- `_cleanup()` is a no-op when no file is open.
- `_reset_for_testing()` becomes `_cleanup()` + `atexit.unregister(_cleanup)`,
  so pytest workers don't accumulate registrations or keep faulthandler on a
  closed file.
- **Unchanged by design:** a hard kill (e.g. Jenkins abort) still leaves an
  empty file (atexit doesn't run); the empty `logs/faulthandler/` folder is
  kept; no pruning of old files (unlinking another process's open file would
  succeed on Linux); `cli/main.py`'s early `faulthandler.enable` stays where it
  is (`tests/cli/test_main.py` enforces its position).
- **Test isolation.** An autouse fixture in `tests/cli/commands/conftest.py`
  patches `enable_crash_logging` in the six command modules, mirroring
  `_mock_resolve_claude_settings_path`. Tests that patch it explicitly with
  `@patch(...)` stack on top and keep working.

## Files

Modified:

- `src/mcp_coder/utils/crash_logging.py` — `_cleanup()`, atexit registration,
  `_reset_for_testing()`, docstrings (step 1)
- `tests/utils/test_crash_logging.py` — new cleanup tests, one-file assertion
  in the idempotent test (step 1)
- `tests/cli/commands/conftest.py` — autouse `_mock_enable_crash_logging`
  fixture (step 2)
- `vulture_whitelist.py` — whitelist the new fixture (step 2)

Created: none (besides these plan files). No new modules or folders.

## Steps

1. `step_1.md` — exit cleanup in `crash_logging.py` + tests.
2. `step_2.md` — autouse fixture in `tests/cli/commands/conftest.py`.
