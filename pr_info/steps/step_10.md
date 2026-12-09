# Step 10 — Settings writes off the UI thread (rule U6)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_10.md`). Implement only this step with TDD: tests first, then code. `hub/core/settings.py` stays a leaf module (no `DaemonWorkers`, no `hub.core` imports). Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/core/settings.py`, `src/mcp_coder/hub/core/app.py`, `src/mcp_coder/hub/core/engine.py`
- New tests: `tests/hub/core/test_settings_writer.py`
- Modify tests: `tests/hub/core/test_app.py` (`test_settings_saved_to_the_given_path` calls `engine.settings.flush()` before reading `hub.json`), `tests/hub/core/test_engine_stop.py` if it lists thread names

## WHAT

```python
class SettingsStore:
    def start_writer(self) -> None   # opt-in; starts daemon thread "hub-settings"; no-op if running or closed
    def flush(self) -> None          # blocks until every update so far is on disk (no-op without writer)
    def close(self) -> None          # flush, end the thread; later updates write synchronously; idempotent
    def update(self, path, fn, *, notify=True) -> None   # memory change stays synchronous
```

Internals: `self._lock` becomes `threading.Condition()` (used as the lock everywhere); fields `_thread`, `_dirty`, `_writing`, `_closing`. `_save()` is split so the file write is a function of `(path, text, backup_corrupt)`:

```python
def _write_file(path: Path, text: str, backup_corrupt: bool) -> None   # module-level; today's backup + tmp + os.replace + retry
```

`app.py` `_build`: `store.start_writer()` and `resources.callback(store.close)` (a failed build ends the thread).
`engine.py` `stop()`: `self._store.close()` right after the scheduler thread join, **before** `self._cycle_runner.stop_all()` and before `self._resources.close()` (also covers `run_hub`'s `except BaseException: engine.stop()` path).

## HOW

- `update`: under the lock change `_data`; with a running writer set `_dirty = True` and `notify_all()`; without one, write synchronously as today (`json.dumps` + `_write_file`, corrupt backup once).
- Writer: serialises the latest full `_data` under the lock and writes outside it, looping while dirty → writes coalesce and the last state wins by construction. Readers (`get`, `snapshot`) never wait for the disk.
- The corrupt-file backup (`hub.json.bak`) is done by whoever writes first (writer or sync path) and only once.
- An unexpected exception in the writer is logged and clears `_writing` (flush never hangs).

## ALGORITHM

```text
_run: loop:
    with cond: wait while not dirty and not closing
               if not dirty: return
               text = json.dumps(data, indent=2); backup = corrupt; corrupt = dirty = False; writing = True
    try: _write_file(path, text, backup)  except Exception: log
    finally: with cond: writing = False; notify_all()
flush: with cond: wait while thread alive and (dirty or writing)
close: flush; with cond: closing = True; notify_all(); join thread; thread = None
```

## DATA

`hub.json` content unchanged (indent 2).

## Tests (write first)

`tests/hub/core/test_settings_writer.py` (tmp path):
- With the writer: `update` → `get` returns the new value at once; after `flush()` the file holds it.
- Many updates then `flush()` → file holds the last state (coalescing; optionally assert fewer writes than updates by patching `_write_file` with a counter).
- Thread named `hub-settings`, `daemon is True`; after `close()` it is gone; an `update` after `close()` is on disk without `flush()`.
- Without `start_writer()` behaviour is synchronous (existing `tests/hub/core/test_settings.py` stays green).
- Corrupt `hub.json` + writer → `hub.json.bak` created on the first write.
- `build_engine(...)` then `engine.stop()` → no `hub-settings` thread left.

## Checks

Format, mypy, ruff; pytest unit filter on `tests/hub/core/test_settings_writer.py tests/hub/core/test_settings.py tests/hub/core/test_app.py tests/hub/core/test_engine_stop.py`; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_app.py tests/hub/ui/test_persistence.py`; full unit suite. Commit: `perf(hub): write hub.json on a settings writer thread (#1662)`.
