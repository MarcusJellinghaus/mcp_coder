# Step 15 — `hub.log` and root logger level

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_15.md`. Implement step 15
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary. Produce exactly one commit.

## WHERE

- Modify `src/mcp_coder/hub/core/log_handlers.py`
- Modify `src/mcp_coder/hub/core/engine.py` (`start` / `stop`)
- Modify `tests/hub/conftest.py` (autouse redirect)
- Create `tests/hub/core/test_log_file.py`
- Modify `tests/hub/core/test_engine_log_handlers.py` (root level)
- Modify `vulture_whitelist.py` (`_redirect_hub_log`)

## WHAT

```python
# log_handlers.py
HUB_LOG_MAX_BYTES = 5 * 1024 * 1024
HUB_LOG_BACKUPS = 3

def hub_log_path() -> Path                                  # <app data>/logs/hub.log
def _hub_file_handler(settings: Settings) -> logging.Handler
HUB_FILE = LogHandlerSpec("hub_file", 10, _hub_file_handler)   # before F6's ring buffer
LOG_HANDLERS: list[LogHandlerSpec] = [HUB_FILE]

# engine.py (HubEngine)
self._root_level: int | None      # set in start(), restored and cleared in stop()

# tests/hub/conftest.py
@pytest.fixture(autouse=True)
def _redirect_hub_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None
```

## HOW

- `hub_log_path()` = `get_user_app_data_dir("mcp_coder") / "logs" / "hub.log"`
  (same helper as `default_settings_path`).
- `_hub_file_handler` calls the module-level `hub_log_path()` at call time (so the test
  redirect works), `mkdir(parents=True, exist_ok=True)` on its folder, returns
  `RotatingFileHandler(path, maxBytes=HUB_LOG_MAX_BYTES, backupCount=HUB_LOG_BACKUPS,
  encoding="utf-8", delay=True)` with a formatter
  `"%(asctime)s %(levelname)s %(name)s: %(message)s"`.
- `HubEngine.start()`: before attaching the handlers, `root = logging.getLogger()`,
  `self._root_level = root.level`, `root.setLevel(min(root.level, logging.INFO))`
  (keep `NOTSET` as is). `stop()`: after detaching the handlers, restore
  `self._root_level` and set it to `None`. The console handler keeps its own OUTPUT
  level (no change).
- Autouse fixture: `monkeypatch.setattr(log_handlers, "hub_log_path", lambda: tmp_path
  / "logs" / "hub.log")`; covers `tests/hub/core/test_app.py`,
  `tests/hub/core/footer/test_basic.py`, the real-data probe and every UI test.

## ALGORITHM

```
start(): self._root_level = root.level; if root.level != NOTSET: root.setLevel(min(root.level, INFO)); attach handlers ...
stop():  ... detach handlers; if self._root_level is not None: root.setLevel(self._root_level); self._root_level = None
```

## DATA

- `engine.log_handlers["hub_file"]` is the `RotatingFileHandler`.

## Tests (write first)

`tests/hub/core/test_log_file.py`:
- `build_engine(HubOptions(), cb, settings_path=tmp_path / "hub.json",
  registry_provider=empty_registry)` → `engine.log_handlers["hub_file"]` is a
  `RotatingFileHandler` with `maxBytes == 5 MB`, `backupCount == 3`, encoding utf-8, its
  `baseFilename` under the redirected path (not the user's app data).
  (Not started — this test only inspects the built handler.)
- `engine_factory(log_handlers=build_log_handlers(log_handlers.LOG_HANDLERS, Settings({})))`
  with the root logger at WARNING: after `engine.start()` an INFO record with `"ä"`
  lands in the file (read as utf-8); after `engine.stop()` the root level is WARNING again.
- Rotation: a handler with the redirected path, `doRollover()` → `hub.log.1` exists.
- `hub_log_path()` unpatched (call the original via `monkeypatch.undo()` or the saved
  function) ends with `logs/hub.log` under `get_user_app_data_dir("mcp_coder")`
  (patch `get_user_app_data_dir` to `tmp_path`; no file is created).

`tests/hub/core/test_engine_log_handlers.py`: add — root level restored after `stop()`
when it was WARNING and when it was DEBUG (DEBUG stays DEBUG while running).
