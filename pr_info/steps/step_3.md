# Step 3 — `run_hub` applies the saved log level after `engine.start()`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only. Steps 1–2 are done.
> TDD: extend `tests/hub/ui/test_app.py` first, then change `src/mcp_coder/hub/ui/app.py`.
> If the `hub_ui_integration` run reports the tests in `test_app.py` as skipped because PySide6 or pytest-qt is missing, write one line to `pr_info/.blocked.txt` and stop.
> Run the checks listed in the summary, including `markers=["hub_ui_integration"]`, then commit with message
> `feat(hub): apply saved log level at hub start (#1579)`.

## WHERE

- `src/mcp_coder/hub/ui/app.py`
- `tests/hub/ui/test_app.py`
- `vulture_whitelist.py`: whitelist the new autouse fixture `_restore_root_level` from `test_app.py` (`_._restore_root_level`), with a comment line naming the file, following the pattern at `vulture_whitelist.py:679-741`.

## WHAT

```python
import logging
from ..core.log_buffer import parse_log_level, set_log_level
from .base import HubEngineLike

logger = logging.getLogger(__name__)

def _apply_saved_log_level(engine: HubEngineLike) -> None:
    """Set ``hub.log`` and the log buffer to the saved ``log.level``.

    The saved level wins over ``--log-level``, which keeps the console level.
    An invalid saved value means INFO and one warning.
    """
```

## HOW

- In `run_hub`, call `_apply_saved_log_level(engine)` right after `engine.start()`, inside the existing `try`: a failure there still stops the engine.
- The warning is logged after `start()`, so it reaches `hub.log` and the buffer.
- `HubEngineLike` already exposes `settings` (through `ToggleTarget`) and `log_handlers`, so no protocol change is needed.
- `engine.stop()` already restores the root level from before the hub started; nothing to add for shutdown.

## ALGORITHM

```
saved = engine.settings.get("log.level")
level = parse_log_level(saved)
if level is None:
    logger.warning("Invalid hub log level %r in hub.json, using INFO", saved); level = logging.INFO
set_log_level(engine.log_handlers, level)
```

## DATA

None returned. Side effects:
- the `"hub_file"` and `"log_buffer"` handler levels are set when those handlers exist;
- the root level is set to `min(level, console level)`.

## Tests (`tests/hub/ui/test_app.py`)

- Add an autouse fixture `_restore_root_level`: save `logging.getLogger().level`, yield, set it back. `run_hub` now changes the global root level even with the `FakeEngine`.
- Each test sets `run_engine.log_handlers = {"hub_file": logging.NullHandler(), "log_buffer": RingBufferHandler()}`, quits with `QTimer.singleShot(100, QApplication.quit)`, and asserts after `run_hub(HubOptions()) == 0`.

1. **Saved level applied:**
   - save `"WARNING"` with `run_engine.settings.update("log.level", lambda _: "WARNING")`;
   - both handlers end at `logging.WARNING`;
   - wrap `app_module.set_log_level` with `monkeypatch` to record `run_engine.started` at call time; it is `True` (the call comes after `start()`).
2. **Invalid saved level:** save `"OUTPUT"`. Both handlers end at INFO, and `caplog` holds exactly one WARNING record from `mcp_coder.hub.ui.app` whose message mentions the log level.
3. **No saved level:** both handlers end at INFO and no warning is logged.
