# Summary — #1695 Refactor: extract a `SourceRunner` from `hub/core/engine.py`

Part of #1629. `src/mcp_coder/hub/core/engine.py` has 659 lines and is mostly one class, `HubEngine`. Source scheduling moves into a new `SourceRunner` in `src/mcp_coder/hub/core/engine_sources.py`, the same pattern as `ActionRunner` (`engine_actions.py`) and `CycleRunner` (`engine_cycles.py`). This is a refactor, not a pure move: method bodies move unchanged except that `self._…` references become the runner's own fields or engine callbacks.

Behaviour stays the same. That covers scheduling order, reruns and waiters, the rate-limit pause, follower triggers, thread names (`hub-source-*`, `hub-publish-*`), log messages and `RefreshOutcome`s. Everything moved as-is follows `.claude/knowledge_base/refactoring_principles.md`.

## Architectural / design changes

| Before | After |
|---|---|
| `HubEngine` owns the `hub-source` pool (4 workers), the `github` source set and every source path | `SourceRunner` owns them; `HubEngine` delegates |
| `HubEngine.refresh` holds the fan-out | `HubEngine.refresh` is a one-line wrapper → `SourceRunner.refresh` (kept public: `ActionRunner`, `_finish_cycle` and `_on_settings_change` call it) |
| `tick` calls `due(..., github=self._github)` and `self._start_source` | `tick` calls `self._source_runner.due_locked(...)` inside its **unchanged** locked block, then `self._source_runner.start_source(...)` |
| `stop` shuts down `_source_workers` | `stop` calls `self._source_runner.shutdown(...)` in the same position, with the same deadline |

Shared state (it stays on the engine and the runner gets the same objects):
- `_sched_lock`: **one** `threading.Lock`, passed to the runner. Every block that is atomic today stays one `with` block. `due_locked` never takes the lock (the caller holds it). In `start_source`, the item update and the active-keys read stay in one locked block in the runner.
- `_sources` (`FactSource`s by name) and `_items` (`ItemState`s by name, built in `_sources` order): both stay engine fields, and the same dict objects are passed to the runner. The order of `_sources` drives `due()` order and follower order.
- `EngineState`, the engine's `_publish_workers` (1 worker), the clock and the interval policy are passed as objects.
- These are callbacks, read at call time: the registry (`lambda: self._registry[0]`), settings (`settings.snapshot`), the snapshot (`lambda: self._snapshot`) and the active keys (`lambda: self._active_keys`, a plain read, never takes the lock), plus `publish=self._publish`, `active_pause=self._active_pause` and `pause=self._pause`.
- `_paused_until`, `_intervals` and `_active_keys` stay engine fields.

What stays in `engine.py`: `_publish`, `_loop`, `tick`, `start`, `stop`, the rate-limit pause (`_pause`, `_active_pause`, `RATE_LIMIT_PAUSE`), cycles, actions and settings. `_finish_source` keeps running on the engine's single publish worker (`hub-publish-0`), and the runner calls `publish` directly, never through `submit`. The order stays publish → resolve waiters → rerun → followers.

`engine_sources.py` does not import from `.engine` (cyclic import). Its callback types are declared locally.

Seams for later issues:
- #1662 widens the runner's `publish: Callable[[], None]` callback; its "footer-only source set" goes into `SourceRunner`.
- #1664 computes its change signature in `HubEngine._publish`. A change to `due()`'s signature is followed in `SourceRunner.due_locked`.

## Files

| Path | Change |
|---|---|
| `src/mcp_coder/hub/core/engine_sources.py` | **new**: `SourceRunner` (~230 lines) |
| `src/mcp_coder/hub/core/engine.py` | **modified**: source methods removed, constructor wiring, delegation in `tick` / `refresh` / `stop`, imports (~545 lines) |

No changes to tests, `.importlinter`, `tach.toml`, docs or the vulture whitelist. The `tests/hub/core/test_engine_*.py` files are the safety net and stay unchanged; the test count stays the same.

## Steps

1. [step_1.md](./step_1.md): create `SourceRunner` and wire `HubEngine` to it (one commit; there is no stable state between the two).
