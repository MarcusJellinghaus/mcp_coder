# Step 2 — Register the `"log_buffer"` handler; factories' start level; `log.level` default

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only. Step 1 (`hub/core/log_buffer.py`) is done.
> TDD: extend `tests/hub/core/test_log_file.py` and `tests/hub/core/test_settings.py` first, then change `src/mcp_coder/hub/core/log_handlers.py` and `src/mcp_coder/hub/core/settings.py`.
> Do not touch `hub/core/engine.py` or `tests/hub/conftest.py`. If either seems needed, write one line to `pr_info/.blocked.txt` and stop.
> Run the checks listed in the summary, then commit with message
> `feat(hub): register log ring buffer handler and saved log level (#1579)`.

## WHERE

- `src/mcp_coder/hub/core/log_handlers.py`
- `src/mcp_coder/hub/core/settings.py`
- `tests/hub/core/test_log_file.py`
- `tests/hub/core/test_settings.py`

## WHAT

`settings.py`: add one key to `DEFAULTS`:
```python
"log": {"level": "INFO"},
```

`log_handlers.py`:
```python
from .log_buffer import HUB_FILE_ID, LOG_BUFFER_ID, RingBufferHandler, parse_log_level

def _start_level(settings: Settings) -> int:
    """The saved ``log.level``; INFO when invalid (``run_hub`` warns, not the factory)."""

def _hub_file_handler(settings: Settings) -> logging.Handler      # now uses settings
def _log_buffer_handler(settings: Settings) -> logging.Handler    # new

HUB_FILE = LogHandlerSpec(HUB_FILE_ID, 10, _hub_file_handler)
LOG_BUFFER = LogHandlerSpec(LOG_BUFFER_ID, 20, _log_buffer_handler)
LOG_HANDLERS: list[LogHandlerSpec] = [HUB_FILE, LOG_BUFFER]
```

## HOW

- `_hub_file_handler`:
  - drop `del settings`;
  - after `setFormatter`, call `handler.setLevel(_start_level(settings))`.
- `_log_buffer_handler`: `handler = RingBufferHandler()`, then `handler.setLevel(_start_level(settings))`; return it.
- No factory calls `set_log_level` or touches the root logger.
- Update the module docstring: the handlers are built by `build_engine` and attached by `HubEngine.start()`.

## ALGORITHM

```
def _start_level(settings):
    level = parse_log_level(settings.get("log.level"))
    return logging.INFO if level is None else level
```

## DATA

`build_log_handlers(LOG_HANDLERS, settings)` returns `{"hub_file": RotatingFileHandler, "log_buffer": RingBufferHandler}` in that order. Both handlers are at the saved level.

## Tests

`tests/hub/core/test_log_file.py`. Close every handler a test builds.

1. `build_engine(...)` has `list(engine.log_handlers) == ["hub_file", "log_buffer"]`, and `"log_buffer"` is a `RingBufferHandler`. Extend the existing `test_build_engine_has_rotating_hub_file_handler`, or add a sibling test. Close both handlers.
2. Parametrized start level for both specs (`HUB_FILE.factory`, `LOG_BUFFER.factory`):
   - `Settings({})` → INFO;
   - `{"log": {"level": "WARNING"}}` → WARNING;
   - `{"log": {"level": "DEBUG"}}` → DEBUG;
   - `"OUTPUT"`, `"bogus"`, `5` → INFO.
3. Building a factory leaves `logging.getLogger().level` unchanged and emits no warning (check with `caplog`, so no record is at WARNING or above).
4. Running engine: `engine_factory(log_handlers=build_log_handlers(LOG_HANDLERS, Settings({})))`, then `start()`, then an INFO record on `mcp_coder.hub.test_probe`. The record shows up in `engine.log_handlers["log_buffer"].snapshot_since(0)`. After `stop()`, the buffer handler is no longer in `root.handlers`. Save and restore `root.level` as the existing test does.

`tests/hub/core/test_settings.py`:

5. `Settings({}).get("log.level") == "INFO"`, and a saved `{"log": {"level": "ERROR"}}` wins.
