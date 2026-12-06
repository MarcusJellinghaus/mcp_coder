# Step 16 — Single-instance lock

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_16.md`. Implement step 16
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/core/instance.py`
- Modify `src/mcp_coder/hub/core/app.py` (`build_engine`)
- Modify `src/mcp_coder/hub/core/engine.py` (`resources`)
- Modify `src/mcp_coder/hub/ui/app.py` (`run_hub`)
- Create `tests/hub/core/test_instance.py`
- Modify `tests/hub/ui/test_app.py`

## WHAT

```python
# hub/core/instance.py
def default_lock_path() -> Path                          # <app data>/hub.lock
def hold_instance_lock(stack: ExitStack, path: Path) -> None   # raises FileLockTimeout

# hub/core/app.py
def build_engine(options, on_snapshot, *, settings_path=None, registry_provider=None,
                 single_instance: bool = False, lock_path: Path | None = None) -> HubEngine

# hub/core/engine.py
HubEngine.__init__(..., resources: ExitStack | None = None)   # closed at the end of stop()

# hub/ui/app.py
ALREADY_RUNNING = "hub already running"
```

## HOW

- `instance.py` imports `file_lock` (and re-raises its `FileLockTimeout`) from the
  `mcp_coder.mcp_workspace` shim, never `mcp_workspace` directly.
  `hold_instance_lock`: `stack.enter_context(file_lock(path, timeout=0))`.
- `build_engine`: create `resources = ExitStack()`; if `single_instance`, take the lock
  **before** `build_log_handlers` (a second instance must not touch `hub.log`), path =
  `lock_path or instance.default_lock_path()` (module attribute, patchable); pass
  `resources=resources` to `HubEngine`; on any exception while building →
  `resources.close()` and re-raise. Default `single_instance=False` keeps the existing
  tests and the probe unchanged.
- `HubEngine.stop()`: last line `self._resources.close()` (releases the lock); the
  default is an empty `ExitStack()`.
- `run_hub`: `build_engine(options, bridge.on_snapshot, single_instance=True)` inside
  `try`; `except FileLockTimeout: print(ALREADY_RUNNING, file=sys.stderr); return 1` —
  before the window exists. Only `FileLockTimeout` is caught (it subclasses `OSError`;
  other `OSError`s propagate). No bring-to-front.

## ALGORITHM

```
resources = ExitStack()
try:
    if single_instance: instance.hold_instance_lock(resources, lock_path or instance.default_lock_path())
    store = SettingsStore(...); handlers = build_log_handlers(...)
    return HubEngine(..., resources=resources)
except BaseException: resources.close(); raise
```

## DATA

- `<app data>/hub.lock` (never deleted; the OS lock dies with the process, D-29).

## Tests (write first)

`tests/hub/core/test_instance.py` (Qt-free):
- Every `build_engine` call in this file passes `settings_path=tmp_path / "hub.json"`
  and `registry_provider=empty_registry` (as step 15's test does), so no test opens the
  user's real `hub.json` or uses the real `RegistryLoader`.
- Two `build_engine(HubOptions(), cb, settings_path=tmp_path / "hub.json",
  registry_provider=empty_registry, single_instance=True, lock_path=tmp_path /
  "hub.lock")` in one process: the second raises `FileLockTimeout` (the per-path
  thread lock times out).
- The second attempt does not create the redirected `hub.log` folder / file and builds
  no handlers (patch `log_handlers.build_log_handlers` with a spy → not called).
- `engine.stop()` releases the lock: a third build after stopping the first succeeds.
- `single_instance=False` (default) twice → both build.
- `default_lock_path()` ends with `hub.lock` under `get_user_app_data_dir("mcp_coder")`.

`tests/hub/ui/test_app.py` (`hub_ui_integration`):
- Patch `instance.default_lock_path` to `tmp_path / "hub.lock"`, hold it with
  `file_lock(path, 0)` in the test, call `run_hub(HubOptions())` → returns 1, stderr has
  `"hub already running"`, no window was created, the redirected `hub.log` does not
  exist.
- Existing `run_hub` tests patch `build_engine` with a function accepting
  `single_instance`.
