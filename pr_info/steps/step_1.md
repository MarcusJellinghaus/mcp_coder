# Step 1 — Extract `SourceRunner` into `engine_sources.py` and delegate from `HubEngine`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) for issue #1695.
> Move the source scheduling of `HubEngine` (`src/mcp_coder/hub/core/engine.py`) into a new class `SourceRunner` in `src/mcp_coder/hub/core/engine_sources.py` exactly as described below. Bodies move unchanged apart from the reference rewrites listed. Follow `.claude/knowledge_base/refactoring_principles.md`. Do not edit any test file. Run the checks listed at the end; all must pass. One commit.

## Precondition

- `src/mcp_coder/hub/core/engine.py` contains `def _start_source(`, `def _run_source(`, `def _finish_source(`, `def _release_source(`, `def _trigger_followers(` and `self._source_workers = DaemonWorkers("hub-source", 4)`. If any is missing, write one line to `pr_info/.blocked.txt` and stop.
- `src/mcp_coder/hub/core/engine_sources.py` does not exist yet. If it exists, write one line to `pr_info/.blocked.txt` and stop.

## Tests (TDD note)

No new tests: the issue requires the same test count, and the existing `tests/hub/core/test_engine_*.py` files cover every source path through `HubEngine`'s public API. They are the safety net and stay unedited. Before any edit, take a green baseline with the same command as check 3 (`mcp__mcp-tools-py__run_pytest_check` with the unit-filter markers from `.claude/CLAUDE.md` and `extra_args=["tests/hub"]`) and record the passed count.

## WHERE

- New: `src/mcp_coder/hub/core/engine_sources.py`
- Modified: `src/mcp_coder/hub/core/engine.py`

## WHAT — `engine_sources.py`

Module docstring (for example, "Source scheduling of the hub engine: the `hub-source` pool (4 workers), reruns, waiters, followers. Merge and publish run on the engine's publish worker."), `from __future__ import annotations`, and `logger = logging.getLogger(__name__)`. **No import from `.engine`.**

```python
__all__ = ["SourceRunner"]

class SourceRunner:  # pylint: disable=too-many-instance-attributes
    """Polls sources on ``hub-source`` (4 workers); queues re-runs; starts followers."""

    def __init__(  # pylint: disable=too-many-arguments
        self,
        sources: Mapping[str, FactSource],
        items: Mapping[str, ItemState],
        state: EngineState,
        publish_workers: DaemonWorkers,
        sched_lock: threading.Lock,
        *,
        clock: Callable[[], datetime],
        policy: IntervalPolicy,
        registry: Callable[[], RepoRegistry],
        settings: Callable[[], Settings],
        snapshot: Callable[[], HubSnapshot],
        active_keys: Callable[[], frozenset[IssueKey]],
        publish: Callable[[], None],
        active_pause: Callable[[datetime], datetime | None],
        pause: Callable[[GitHubRateLimitError], None],
    ) -> None: ...

    def refresh(self, source: str | None = None, full: bool = False) -> Future[RefreshOutcome]: ...
    def due_locked(self, intervals: Mapping[str, timedelta | None], now: datetime, *, paused: bool) -> list[str]: ...
    def start_source(self, name: str, *, full: bool, waiters: list[Future[RefreshOutcome]]) -> None: ...
    def shutdown(self, timeout: float) -> None: ...
    def _run_source(self, name: str, ctx: PollContext) -> None: ...
    def _finish_source(self, name: str, result: SourceResult | None, error: BaseException | None) -> None: ...
    def _release_source(self, name: str) -> tuple[list[Future[RefreshOutcome]], tuple[bool, list[Future[RefreshOutcome]]] | None]: ...
    def _trigger_followers(self, name: str) -> None: ...
```

### `__init__` fields
- `self._sources = sources` and `self._items = items`: the engine's dict objects, **not copies**.
- `self._github = frozenset(s.name for s in sources.values() if s.cost == "github")`: the same set the engine built from its `sources` sequence (the dict holds the same sources).
- `self._state`, `self._publish_workers`, `self._lock = sched_lock`, `self._clock`, `self._policy`, `self._registry`, `self._settings`, `self._snapshot`, `self._active_keys`, `self._publish`, `self._active_pause`, `self._pause`.
- `self._workers = DaemonWorkers("hub-source", 4)`, created last.

### Methods
- `refresh`: the whole body and docstring of today's `HubEngine.refresh`. `self._store.snapshot()` → `self._settings()`; `self._start_source(` → `self.start_source(`.
- `due_locked`: docstring "Return the due sources; the caller holds the scheduler lock." Body: `return due(self._items, intervals, now, paused=paused, github=self._github)`. It must **not** take `self._lock`.
- `start_source`: today's `_start_source`, renamed to public. The rename is an allowed edit.
- `shutdown`: docstring "Shut down the ``hub-source`` workers, waiting up to ``timeout`` seconds." Body: `self._workers.shutdown(timeout)`.
- `_run_source`, `_finish_source`, `_release_source`, `_trigger_followers`: moved as-is.

### Reference rewrites (the only edits inside moved bodies)

| In `engine.py` | In `SourceRunner` |
|---|---|
| `self._sched_lock` | `self._lock` |
| `self._registry[0]` | `self._registry()` |
| `self._store.snapshot()` | `self._settings()` |
| `self._snapshot` (value) | `self._snapshot()` |
| `active_keys = self._active_keys` (inside the `with`) | `active_keys = self._active_keys()` (same line, still inside the `with`) |
| `self._source_workers` | `self._workers` |
| `self._start_source(` | `self.start_source(` |
| `self._publish()`, `self._pause(...)`, `self._active_pause(now)`, `self._clock()`, `self._policy`, `self._state`, `self._publish_workers`, `self._sources`, `self._items`, `self._github` | unchanged spelling, now the runner's fields |

### Imports (engine_sources.py)
`logging`, `threading`; `Callable`, `Mapping` from `collections.abc`; `Future` from `concurrent.futures`; `datetime`, `timedelta` from `datetime`; `GitHubRateLimitError` from `mcp_coder.mcp_workspace_github`; `as_rate_limit` from `mcp_coder.workflow_utils.rate_limit`; `combine`, `resolved` from `.engine_futures`; `HubSnapshot`, `IssueKey` from `.model`; `RepoRegistry` from `.repos`; `RefreshOutcome`, `SourceResult` from `.results`; `IntervalPolicy`, `ItemState`, `current_intervals`, `due` from `.scheduler`; `Settings` from `.settings`; `FactSource`, `PollContext` from `.sources.base`; `EngineState` from `.state`; `DaemonWorkers` from `.workers`.

## WHAT — `engine.py` edits

1. **`__init__`**
   - Remove `self._github = ...` and `self._source_workers = DaemonWorkers("hub-source", 4)`.
   - Keep `self._items = {name: ItemState() for name in self._sources}`.
   - Right after `self._publish_workers = DaemonWorkers("hub-publish", 1)`, add:
     ```python
     self._source_runner = SourceRunner(
         self._sources,
         self._items,
         self._state,
         self._publish_workers,
         self._sched_lock,
         clock=clock,
         policy=self._policy,
         registry=lambda: self._registry[0],
         settings=settings.snapshot,
         snapshot=lambda: self._snapshot,
         active_keys=lambda: self._active_keys,
         publish=self._publish,
         active_pause=self._active_pause,
         pause=self._pause,
     )
     ```
2. **`tick`**: only two lines change.
   - In the first `with self._sched_lock:` block: `names = due(self._items, intervals, now, paused=paused, github=self._github)` → `names = self._source_runner.due_locked(intervals, now, paused=paused)`. The block stays one block.
   - In the loop: `self._start_source(name, full=False, waiters=[])` → `self._source_runner.start_source(name, full=False, waiters=[])`.
   - The `next_due` block stays unchanged (it still reads `self._items` under `self._sched_lock`).
3. **`refresh`**: keep the signature and docstring; the body becomes `return self._source_runner.refresh(source, full)`.
4. **`stop`**: `self._source_workers.shutdown(max(0.0, deadline - time.monotonic()))` → `self._source_runner.shutdown(max(0.0, deadline - time.monotonic()))`, on the same line position (before the action and publish shutdowns).
5. **Delete** `_start_source`, `_run_source`, `_finish_source`, `_release_source` and `_trigger_followers` from `HubEngine`.
6. **Imports**
   - Add `from .engine_sources import SourceRunner`.
   - Remove: `combine`, `resolved` (the whole `.engine_futures` import line, if nothing else uses it); `SourceResult` from `.results`; `due` from `.scheduler`; `PollContext` from `.sources.base`.
   - Keep: `as_rate_limit` (`_finish_cycle`), `ItemState`, `next_due`, `current_intervals`, `IntervalPolicy`, `Future`, `RefreshOutcome`, `FactSource`, `DaemonWorkers`.
   - Let ruff report anything left unused; do not remove imports that are still used.

## ALGORITHM (`tick` after the change; everything else is unchanged)

```
with sched_lock:                      # one block, as today
    set _intervals; resume pause if expired; paused = _paused_until is not None
    names = source_runner.due_locked(intervals, now, paused=paused)   # no lock taken inside
for name in names: source_runner.start_source(name, full=False, waiters=[])
cycle_runner.start_due(...)
with sched_lock: dues = {name: next_due(item, intervals.get(name), now) for name, item in _items.items()}
```

## DATA

- `due_locked` → `list[str]` (due source names in `_items` order).
- `refresh` → `Future[RefreshOutcome]` (unchanged contract).
- `_release_source` → `(waiters, (full, next_waiters) | None)` (unchanged).

## Invariants to verify in the diff

- `_sched_lock` is the only scheduler lock; `SourceRunner._lock is HubEngine._sched_lock`. It is a plain `Lock`, not an `RLock`.
- `due_locked` and the `active_keys` callback never acquire a lock.
- `start_source`: the pause check (`self._active_pause`) is still **before** its `with self._lock:`; the item update and the `active_keys` read are inside the one `with`.
- `_finish_source` calls `self._publish()` directly, then resolves the waiters, then the rerun, then the followers (order unchanged); `_run_source` still submits `_finish_source` to `self._publish_workers`.
- The log messages "Hub source %s failed: %s" and "Hub source %s: merge failed" are unchanged; only the logger name becomes `mcp_coder.hub.core.engine_sources`.

## Checks (all must pass before the commit)

1. `mcp__mcp-workspace__check_file_size(max_lines=650)`: neither file is listed; `engine.py` is ≤ ~550 lines.
2. `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`.
3. `mcp__mcp-tools-py__run_pytest_check` with the unit-filter markers from `.claude/CLAUDE.md` and `extra_args=["tests/hub"]`. The passed count must equal the baseline.
4. `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_vulture_check`, `mcp__mcp-tools-py__run_lint_imports_check` and `mcp__mcp-tools-py__run_tach_check` (the issue's acceptance criteria require them).
5. Full unit suite once.
6. Compact diff (`mcp__mcp-workspace__git` `diff`): only the new class, moved bodies, delegation, constructor wiring and imports.
7. `mcp__mcp-tools-py__run_format_code`, then commit `engine.py` and `engine_sources.py` with the message `refactor(hub): extract SourceRunner from engine.py (#1695)`.
