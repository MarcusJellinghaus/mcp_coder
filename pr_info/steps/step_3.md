# Step 3 — `hub-launch.log`, level rule fix, cycle failures on the cycle logger

See `pr_info/steps/summary.md` (rows "Launch log" and "Cycle errors").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Implement step 3 only, test first: add the `launch_file` handler spec writing
> `hub-launch.log` (fixed INFO, bot / launch loggers only), fix `set_log_level`
> so only `hub_file` / `log_buffer` follow `log.level`, and log failed cycle
> runs on the cycle's own logger. Define `LAUNCH_LOGGERS` once in
> `log_handlers.py` and import it in `hub/ui/log_view.py`. Redirect the new log path in
> `tests/hub/conftest.py`. Update `docs/hub/architecture.md`. Run the checks
> from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/log_handlers.py`
- `src/mcp_coder/hub/core/log_buffer.py` (`set_log_level`, new `LAUNCH_FILE_ID`)
- `src/mcp_coder/hub/core/cycles/launch_bot.py` (`LOGGER_NAME`, `LaunchBotCycle.log_name`)
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` (`InteractiveLaunchCycle.log_name`)
- `src/mcp_coder/hub/core/engine.py` (`_finish_cycle`)
- `src/mcp_coder/hub/ui/log_view.py` (drop its own `LAUNCH_LOGGERS` frozenset at line 66 and its `__all__` entry; import `LAUNCH_LOGGERS` from `..core.log_handlers`)
- `tests/hub/conftest.py` (`_redirect_hub_log` also patches `hub_launch_log_path`)
- `tests/hub/core/test_log_file.py`, `tests/hub/core/test_log_buffer.py`, `tests/hub/core/test_engine_log_handlers.py`, `tests/hub/core/test_engine_cycles.py`, `tests/hub/ui/test_log_view.py`
- `docs/hub/architecture.md` (log files)

## WHAT

`log_buffer.py`:

```python
LAUNCH_FILE_ID = "launch_file"

def set_log_level(handlers, level) -> None:
    # only HUB_FILE_ID / LOG_BUFFER_ID get ``level`` and are left out of the root minimum;
    # every other root handler (console, launch_file) counts towards it
```

`log_handlers.py`:

```python
LAUNCH_LOG_MAX_BYTES = 1024 * 1024
LAUNCH_LOG_BACKUPS = 3
LAUNCH_LOGGERS: frozenset[str] = frozenset({launch_bot.LOGGER_NAME, launch_log.LOGGER_NAME})
# the one definition: the launch-log filter and the log view's "launches only" filter both use it

def hub_launch_log_path() -> Path: ...           # <app data>/logs/hub-launch.log
def _is_launch_record(record: logging.LogRecord) -> bool: ...  # name == or startswith(f"{n}.")
def _launch_file_handler(settings: Settings) -> logging.Handler: ...  # fixed INFO, filter, same format

LAUNCH_FILE = LogHandlerSpec(LAUNCH_FILE_ID, 30, _launch_file_handler)
LOG_HANDLERS = [HUB_FILE, LOG_BUFFER, LAUNCH_FILE]
```

`launch_bot.py`: `LOGGER_NAME = "mcp_coder.hub.bot"`; `logger = logging.getLogger(LOGGER_NAME)`; `LaunchBotCycle.log_name = LOGGER_NAME`.
`interactive_launch.py`: `InteractiveLaunchCycle.log_name = launch_log.LOGGER_NAME`.
`log_view.py`: `from ..core.log_handlers import LAUNCH_LOGGERS`; the `launches_only` filter (`line.logger not in LAUNCH_LOGGERS`) is unchanged.

`engine.py` `_finish_cycle`, failed branch:

```python
logging.getLogger(getattr(cycle, "log_name", __name__)).warning("Hub cycle %s failed: %s", name, last_error)
```

## ALGORITHM

```
set_log_level(handlers, level):
  own = [h for id in (HUB_FILE_ID, LOG_BUFFER_ID) if (h := handlers.get(id))]
  for h in own: h.setLevel(level)
  others = [h.level for h in root.handlers if h not in own]
  root.setLevel(min([level, *others]))
```

## DATA

- `hub-launch.log` line format: `_HUB_LOG_FORMAT` (`%(asctime)s %(levelname)s %(name)s: %(message)s`).

## Tests (write first)

- `test_log_file.py`: the launch handler writes `mcp_coder.hub.bot` and `mcp_coder.hub.launch` INFO records and drops `mcp_coder.hub.core.engine` and `mcp_coder.workflows.coordinator` records; its level stays INFO when `log.level` is `DEBUG` or `WARNING`.
- `test_log_buffer.py`: with handlers `{hub_file, log_buffer, launch_file(INFO)}` attached to root and `set_log_level(..., WARNING)` → root level 20, `hub_file` / `log_buffer` at 30, `launch_file` still 20.
- `test_engine_log_handlers.py`: with `log.level` WARNING an INFO record on `mcp_coder.hub.bot` reaches the launch handler after `engine.start()` + `set_log_level`.
- `test_engine_cycles.py`: a raising cycle with `log_name = "mcp_coder.hub.bot"` logs `Hub cycle … failed` on that logger (`caplog`).
- `test_log_file.py`: `LAUNCH_LOGGERS == {"mcp_coder.hub.bot", "mcp_coder.hub.launch"}`.
- `test_log_view.py`: `log_view` has no `LAUNCH_LOGGERS` of its own (`"LAUNCH_LOGGERS" not in log_view.__all__`); with "launches only" checked, a `mcp_coder.hub.bot` line is shown and a `mcp_coder.hub.core.engine` line is hidden (keep or adapt an existing filter test).
- Existing tests that expect `LOG_HANDLERS` to have two entries or the failure line on the engine logger: update.
