# Step 4 — Coordinator-side logger levels and warn-once

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only.
> Write the tests first, then the code. Run pylint, mypy, the fast pytest set and
> the `hub_ui_integration` marker run; format; one commit.

## Precondition

`tests/hub/ui/test_app.py` needs PySide6 and pytest-qt. If the marker run skips it
because Qt is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/warn_once.py`
- `src/mcp_coder/hub/ui/app.py`
- `tests/hub/core/test_warn_once.py`
- `tests/hub/ui/test_app.py`

## WHAT

`warn_once.py`:

```python
BOT_PATH_LOGGERS: tuple[str, ...] = (
    "mcp_coder.workflows.coordinator.cycle",   # untrusted-body skips, multiple status labels
    "mcp_coder.workflows.pr_health.checks",    # untrusted PR feedback
)
WARN_ONCE_LOGGERS: tuple[str, ...] = SESSION_PATH_LOGGERS + BOT_PATH_LOGGERS

def install(names: Sequence[str] = WARN_ONCE_LOGGERS) -> WarnOnceFilter: ...
def remove(filt: WarnOnceFilter, names: Sequence[str] = WARN_ONCE_LOGGERS) -> None: ...
```

Update the module docstring: the bot cycle's coordinator path repeats the same
WARNINGs every minute. `engine.start()` / `stop()` already call `install()` /
`remove()` with the defaults, so `engine.py` stays untouched.

The docstring also states the trade-off. The filter sits on the whole
`mcp_coder.workflows.coordinator.cycle` logger, so recurring ERRORs there (e.g.
"Failed processing issue #N: …", "Cache failed for … using direct fetch") show
only once per hub run (same logger and rendered message). This is accepted
although the `issue_cache` path's recurring failures must show again, because a
logger-level filter can't tell those messages apart from the every-minute
untrusted-body and multiple-status-label messages, and nothing goes unreported:
a dispatch failure still produces the hub's own cycle-level `failed=True` line on
`mcp_coder.hub.bot` and the footer summary on every cycle; a cache failure falls
back to a direct fetch, so the cycle still dispatches. Only the coordinator's own
detail text is shown once.

`app.py`:

```python
BOT_QUIET_LOGGERS: tuple[str, ...] = (
    "mcp_coder.workflows.coordinator",
    "mcp_coder.jenkins_operations.executor",
    "mcp_coder.workflows.pr_health.checks",
    "mcp_coder.workflow_utils.branch_linkage",
)

def _quiet_bot_loggers() -> dict[str, int]:
    """Set the BOT_QUIET_LOGGERS to WARNING; return their previous levels."""

def _restore_levels(levels: Mapping[str, int]) -> None: ...
```

## HOW

In `run_hub`, call `_quiet_bot_loggers()` right after `build_engine` succeeded (before
`engine.start()`, so the first cycle is already quiet) and restore in a `finally`
that covers the rest of the function (the window build / start error path and the
`app.exec()` return). `run_hub` is called by several tests in one process, so the
restore is required.

## ALGORITHM

```
levels = {name: logging.getLogger(name).level for name in BOT_QUIET_LOGGERS}
for name in BOT_QUIET_LOGGERS: logging.getLogger(name).setLevel(logging.WARNING)
try: <existing window / start / exec code>
finally: for name, level in levels.items(): logging.getLogger(name).setLevel(level)
```

## Tests (first)

- `test_warn_once.py`: `install()` adds the filter to every name in
  `WARN_ONCE_LOGGERS`, including both `BOT_PATH_LOGGERS`; a repeated WARNING on
  `mcp_coder.workflows.coordinator.cycle` passes once; `remove()` detaches it.
- `test_app.py` (existing `run_engine` fixture, quit via `QTimer.singleShot` as in
  `test_ctrl_c_quits_and_restores_sigint_handler`): wrap `run_engine.start` to
  record the four loggers' levels → all `WARNING` when the engine starts; after
  `run_hub` returns → the levels set before the call (set a non-default level on
  one logger first, restore it at teardown). Also restored on the error path
  (`HubMainWindow` patched to raise, as in `test_failed_window_build_stops_the_engine`).
