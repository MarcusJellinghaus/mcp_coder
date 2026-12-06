# Step 4 — Snapshot bridge (latest-wins, `invoke`)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/ui/adapter.py`
- Create `tests/hub/ui/test_adapter.py`

## WHAT

```python
class QtSnapshotBridge(QObject):
    snapshot_ready = Signal(object)      # HubSnapshot, emitted on the UI thread
    invoke = Signal(object)              # Callable[[], None]; run on the UI thread
    _wake = Signal()                     # internal, queued

    def __init__(self, parent: QObject | None = None) -> None: ...
    def on_snapshot(self, snapshot: HubSnapshot) -> None: ...   # engine callback, any thread
    def _deliver(self) -> None: ...                              # UI thread
    def _run(self, fn: object) -> None: ...                      # UI thread
```

## HOW

- Create the bridge on the UI thread (it lives there). Connect `_wake` to `_deliver`
  and `invoke` to `_run` with `Qt.ConnectionType.QueuedConnection`, so both always run
  on the UI thread's event loop, also when emitted from a worker.
- `invoke` usage: `bridge.invoke.emit(lambda: ...)`; `_run` calls the callable.
- No PySide6 import outside this module for the bridge; `hub/ui/__init__.py` unchanged.

## ALGORITHM

```
on_snapshot(snapshot):              # any thread
    with lock: wake = self._pending is None; self._pending = snapshot
    if wake: self._wake.emit()
_deliver():                         # UI thread
    with lock: snapshot, self._pending = self._pending, None
    if snapshot is not None: self.snapshot_ready.emit(snapshot)
```

## DATA

- `_pending: HubSnapshot | None` guarded by a `threading.Lock`.

## Tests (write first, `hub_ui_integration`)

- A snapshot passed to `on_snapshot` from a `threading.Thread` arrives through
  `snapshot_ready` (`qtbot.waitSignal`) and the slot runs on the UI thread
  (`QThread.currentThread() is app.thread()` recorded in the slot).
- Latest-wins: call `on_snapshot` three times (s1, s2, s3) before the event loop runs;
  after `qtbot.waitSignal`, the receiver got exactly `[s3]`.
- `invoke.emit(fn)` from a worker thread runs `fn` on the UI thread.
- Snapshots come from `tests.hub.conftest.make_snapshot`.
