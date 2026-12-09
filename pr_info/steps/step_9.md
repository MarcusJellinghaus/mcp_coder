# Step 9 — Footer-only publishes with staleness guard (rule U4)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`). Steps 2–8 are done (`publish.reuse_previous` exists). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/core/staleness.py`, `publish.py` (defines `FOOTER_ONLY_SOURCES`), `engine_sources.py` (imports it from `publish`), `engine.py`. Dependency direction: `engine_sources` → `publish`, never `publish` → `engine_*`.
- New tests: `tests/hub/core/test_publish_footer_only.py`, `tests/hub/core/test_engine_footer_only.py`

## WHAT

### `staleness.py`

```python
def next_stale_at(
    facts: Iterable[tuple[str, Fact[Any]]],      # (producer name, fact)
    intervals: Mapping[str, timedelta | None],
    now: datetime,
) -> datetime | None:
    """Earliest ``fetched_at + STALE_FACTOR × interval`` still after ``now``; None if none."""
```

### `publish.py`

```python
FOOTER_ONLY_SOURCES: frozenset[str] = frozenset({CPU_SOURCE})   # from .sources.cpu import SOURCE_NAME as CPU_SOURCE; not rate_limit
"""Sources whose successful polls only change the footer (no row reads their facts)."""

FULL_BUILD_FLOOR = timedelta(seconds=30)
"""Contributors read ``now`` (Jenkins running minutes, mismatch rules): rebuild at least this often."""

@dataclass(frozen=True)
class FullBuild:
    at: datetime
    deadline: datetime | None
    stale_globals: frozenset[str]
    paused: bool

def current_stale_globals(inputs: PublishInputs) -> frozenset[str]   # frozenset() while paused
def full_build(inputs: PublishInputs) -> FullBuild                   # marks of a full build
def rows_reusable(last: FullBuild, inputs: PublishInputs) -> bool
def footer_snapshot(prev: HubSnapshot, inputs: PublishInputs, registries: Registries) -> HubSnapshot
def _envelope(inputs: PublishInputs) -> dict[str, Any]   # shared with build_snapshot
def _with_footer(snapshot: HubSnapshot, segments: Sequence[FooterSegment]) -> HubSnapshot  # shared
def _merged_globals(state: StateView) -> dict[PartKey[Any], Fact[Any]]                    # shared
```

`build_snapshot` uses `_envelope`, `_with_footer`, `_merged_globals` (same output as today).

### `engine_sources.py`

```python
from .publish import FOOTER_ONLY_SOURCES   # defined in publish.py; publish never imports an engine_* module

class PublishFn(Protocol):
    def __call__(self, *, footer_only: bool = False) -> None: ...

# SourceRunner.__init__(..., publish: PublishFn, ...)
# _finish_source: self._publish(footer_only=<see HOW>)
```

### `engine.py`

```python
self._last_full: FullBuild | None = None
self._tick_key: tuple[Any, ...] | None = None
def _publish(self, footer_only: bool = False) -> None
```
The `footer_only` parameter stays visible in `_publish` (#1664 will compute its change signature there and must ignore footer-only publishes).

## HOW

- `SourceRunner._finish_source`: `footer_only = outcome is RefreshOutcome.DONE and name in FOOTER_ONLY_SOURCES and result == SourceResult(global_facts=result.global_facts)` (covers the cpu source's empty first result). A failed poll publishes in full.
- `_publish`: build `inputs` as today; if `footer_only and self._last_full is not None and rows_reusable(self._last_full, inputs)` → `footer_snapshot(self._snapshot, inputs, self._registries)`; else full build + `record_first_seen` + `reuse_previous` + `self._last_full = full_build(inputs)`. `_active_keys` and `on_snapshot` as today.
- `footer_snapshot`: `replace(prev, global_facts=<fresh merged globals, STATUS_ROWS kept from prev when present>, **_envelope(inputs))`, then `_with_footer`. Reuses `issues`, `links`, `view_mode`, `scope_rows`, `rows`, `groups`, `column_filters`.
- `_envelope(inputs)`: `repos=_repo_states(inputs)`, `sources=state.sources`, `cycles` (with `paused_until`), `taken_at=now`, `paused_until`, `config_error`.
- `full_build(inputs)`: `deadline = None` while paused, else `next_stale_at` over: shown issue facts (producer `issue_cache`), row facts of those keys (producer = part name, from `state.row_facts`), global facts (producer from `state.global_facts`) **except those of `FOOTER_ONLY_SOURCES` producers** (`cpu`). A footer-only fact is refreshed by footer-only publishes, so a deadline frozen at the full build would expire after 3 × 3 s and force a full build every ~9 s; its staleness (age or `error`) is instead caught at every publish by the `current_stale_globals` comparison in `rows_reusable`. The deadline uses the build's intervals; `tick()` forces a full build when intervals change, so it stays current.
- `tick()`: after computing intervals and the pause, `key = (self._registry, {**cycle_intervals, **intervals}, paused)`; submit `self._publish` (full) when `self._tick_key is not None and key != self._tick_key`; store the key. This replaces the separate `resumed` submit (resume flips `paused`). Registry comparison uses `==`.

## ALGORITHM

```text
next_stale_at: candidates = [f.fetched_at + 3*iv for producer, f in facts
                 if f.error is None and f.fetched_at and (iv := intervals.get(producer)) is not None]
               return min((c for c in candidates if c > now), default=None)
full_build: facts = issue facts + their row facts + global facts whose producer not in FOOTER_ONLY_SOURCES
            deadline = None if paused else next_stale_at(facts, inputs.intervals, inputs.now)
            # footer-only producers excluded: current_stale_globals catches their staleness per publish
rows_reusable(last, inputs):
    return inputs.now - last.at < FULL_BUILD_FLOOR and (last.deadline is None or inputs.now < last.deadline)
       and (inputs.paused_until is not None) == last.paused
       and current_stale_globals(inputs) == last.stale_globals
```

## DATA

- `FullBuild` per engine (last full build).
- Footer-only snapshot: same row/group objects as the previous snapshot, fresh envelope/footer/global facts.

## Tests (write first)

`tests/hub/core/test_publish_footer_only.py`:
- **Guard:** `build_snapshot` twice on the same state except the `CPU` global fact value → equal `rows`, `scope_rows` and `groups` (catches a contributor / selector / link builder / `applies` reading a footer-only fact).
- `next_stale_at`: earliest future deadline; skips facts with `error`, without `fetched_at`, with interval `None`, and already-stale ones (deadline ≤ now); `None` when nothing qualifies.
- `full_build`: `deadline is None` while paused; hidden-repo issues (Show off) are not considered; a `cpu` global fact does not set the deadline.
- `rows_reusable`: false at/after the deadline, at 30 s, on a pause change, on a changed stale-global set (e.g. `CPU` fact with `error`); true otherwise.
- `footer_snapshot`: `groups`/`rows` are `prev`'s objects; `footer`, `taken_at`, `sources`, `repos`, `global_facts[CPU]` are fresh; `STATUS_ROWS` is `prev`'s.

`tests/hub/core/test_engine_footer_only.py` (engine with a fake `cpu`-named source and fake clock, patterned on `tests/hub/core/test_engine_sources.py`):
- After a full publish, a cpu poll → published snapshot `groups is` previous, footer updated.
- Several successive cpu polls (fake clock advanced 3 s each) spanning more than 3 × the cpu interval but less than 30 s → every publish is footer-only (each new snapshot's `groups is` the previous `groups`).
- A failed cpu poll → full build (rows get `cpu` in `stale`).
- Clock moved ≥ 30 s → next cpu poll builds in full.
- `tick()` with a changed (new, unequal) registry submits a publish; a new but equal registry does not.
- `tick()` after a source interval changes (policy returns a different interval) submits a full publish.
- `tick()` once the clock passes `_paused_until` (resume) submits a full publish (today's resume publish, now via the tick key).

## Checks

Format, mypy, ruff; `check_file_size` (engine.py, publish.py ≤ 750 lines); pytest unit filter on `tests/hub/core/test_publish_footer_only.py tests/hub/core/test_engine_footer_only.py tests/hub/core/test_publish.py tests/hub/core/test_staleness.py tests/hub/core/test_engine_sources.py tests/hub/core/test_engine_rate_limit.py tests/hub/core/test_engine_policy.py tests/hub/core/test_engine_registry.py`; full unit suite. Commit: `perf(hub): footer-only publishes for cpu polls (#1662)`.
