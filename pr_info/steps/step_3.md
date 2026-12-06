# Step 3 — Engine (a): workers, state / merge, scheduler, publish pipeline, futures, cycles, `build_engine`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`), plus issue #1569's "Engine" section, the "Pipeline per publish" paragraph and the "Fact sources", "Cycles" and "Actions" rows of the extension-point table. Steps 1–2 are merged. Implement step 3 only, test first: fake sources / cycles / actions and a fake clock live in the test files. Rate-limit pause, interval policy, staleness, busy rows, log handlers and hung-worker handling are step 4 — leave them out. In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

New: `src/mcp_coder/hub/core/workers.py`, `state.py`, `scheduler.py`, `publish.py`, `engine.py`, `engine_cycles.py`, `app.py`.
New (declarations only; the source classes follow in steps 5 / 6): `sources/issue_cache.py`, `sources/sessions.py`.
Extend: `cycles/base.py` (`cycle_repos`).
Tests (under `tests/hub/core/`, mirroring the source tree; `__init__.py` in `tests/hub/core/cycles/`): `test_workers.py`, `test_state.py`, `test_scheduler.py`, `test_publish.py`, `cycles/test_base.py` (`cycle_repos`), `test_engine_cycles.py` (cycles run by the engine / `CycleRunner`), `test_engine_sources.py`, `test_engine_actions.py`, `test_app.py` (`build_engine`, incl. the front-end independence test); helpers `FakeClock`, `FakeSource`, `FakeCycle`, `wait_for(predicate, timeout=5.0)` added to `tests/hub/conftest.py`.

## WHAT

### Part declarations (no logic yet)

```python
# sources/issue_cache.py
@dataclass(frozen=True)
class LaunchPreview:
    eligible: tuple[tuple[str, IssueData], ...] = (); needs_branch: frozenset[IssueKey] = frozenset(); untrusted: frozenset[IssueKey] = frozenset()
LAUNCH_PREVIEW: PartKey[LaunchPreview] = PartKey("launch_preview")
ME: PartKey[str] = PartKey("me")

# sources/sessions.py
@dataclass(frozen=True)
class SessionPart: session: VSCodeClaudeSession; assessment: SessionAssessment; to_be_deleted: bool
SESSIONS: PartKey[tuple[SessionPart, ...]] = PartKey("sessions")
SESSIONS_SUMMARY: PartKey[int] = PartKey("sessions_summary")    # session count of the last good run
```

### `workers.py`

```python
class DaemonWorkers:
    def __init__(self, name: str, count: int) -> None          # starts `count` daemon threads named f"{name}-{i}"
    def submit(self, fn: Callable[..., T], *args: object) -> Future[T]
    def shutdown(self, timeout: float | None) -> None           # None = wait until every worker returned
```

### `state.py`

```python
@dataclass(frozen=True)
class StateView:
    issues: Mapping[IssueKey, Fact[IssueData]]; row_facts: Mapping[str, Mapping[IssueKey, Fact[Any]]]
    global_facts: Mapping[str, Mapping[PartKey[Any], Fact[Any]]]; memory: Mapping[IssueKey, RowMemory]
    sources: Mapping[str, SourceState]; cycles: Mapping[str, CycleState]
    repo_fetched: Mapping[RepoName, datetime]; repo_errors: Mapping[RepoName, str]

class EngineState:                       # every method takes self.lock itself (the merge lock)
    lock: threading.Lock
    def merge(self, producer: str | None, result: SourceResult | CycleResult | ActionResult, *,
              registry: RepoRegistry, replace_globals: bool) -> None
    def mark_error(self, producer: str, message: str) -> None   # producer's row + global facts, and the issue facts of the repos it replaces (repo_owner)
    def update_source(self, name: str, **changes: object) -> None      # dataclasses.replace on SourceState
    def update_cycle(self, name: str, **changes: object) -> None
    def record_first_seen(self, seen: Mapping[IssueKey, tuple[str | None, datetime]]) -> None
    def view(self) -> StateView                                        # shallow copies
```

### `scheduler.py`

```python
@dataclass
class ItemState:                          # mutable, guarded by the engine's scheduler lock
    running: bool = False; last_started: datetime | None = None; rerun: bool = False
    rerun_full: bool = False              # OR of every queued refresh's `full`; passed to the re-run, then reset
    waiters: list[Future[RefreshOutcome]] = field(default_factory=list)       # resolved when the current run ends
    next_waiters: list[Future[RefreshOutcome]] = field(default_factory=list)  # resolved by the queued re-run

def due(states: Mapping[str, ItemState], intervals: Mapping[str, timedelta | None], now: datetime) -> list[str]
def next_due(state: ItemState, interval: timedelta | None, now: datetime) -> datetime | None
```
(step 4 adds the `paused` / `github` arguments.)

### `publish.py`

```python
STATUS_ROWS: PartKey[tuple[StatusRow, ...]] = PartKey("status_rows")

@dataclass(frozen=True)
class Registries:
    selectors: Sequence[RowSelector]; contributors: Sequence[RowContributor]; view_modes: Sequence[ViewMode]
    link_builders: Sequence[LinkIndexBuilder]; grouper: Grouper; segments: Sequence[FooterSegment]

@dataclass(frozen=True)
class PublishInputs:
    state: StateView; registry: RepoRegistry; config_error: str | None; settings: Settings; options: HubOptions; now: datetime

def pre_assess(state: StateView) -> tuple[StatusRow, ...]
def build_snapshot(inputs: PublishInputs, registries: Registries) -> tuple[HubSnapshot, dict[IssueKey, tuple[str | None, datetime]]]
```

### `cycles/base.py`

`def cycle_repos(toggle: Literal["interactive","bot"], registry: RepoRegistry, settings: Settings, options: HubOptions) -> tuple[RepoName, ...]`

### `engine_cycles.py`

```python
class CycleRunner:                      # owns one DaemonWorkers(1) per cycle; start_due creates a fresh stop Event per run
    def __init__(self, cycles: Sequence[Cycle], on_done: Callable[[Cycle, CycleResult | None, BaseException | None], None]) -> None
    def start_due(self, now: datetime, intervals: Mapping[str, timedelta | None], make_ctx: Callable[[Cycle, threading.Event], CycleContext | None]) -> None
    def stop_empty(self, repo_sets: Mapping[str, tuple[RepoName, ...]]) -> None   # set stop of a running cycle whose repo set became empty
    def mark_done(self, name: str) -> None
    def stop_all(self) -> None          # set every stop event, join every cycle worker (no timeout)
    def states(self) -> Mapping[str, ItemState]
```

### `engine.py`

```python
class HubEngine:
    def __init__(self, *, options: HubOptions, sources: Sequence[FactSource], cycles: Sequence[Cycle],
                 selectors, contributors, view_modes, columns, link_builders, grouper, actions, segments,
                 settings: SettingsStore, on_snapshot: Callable[[HubSnapshot], None],
                 clock: Callable[[], datetime] = _utc_now,
                 registry: Callable[[], tuple[RepoRegistry, str | None]] = _empty_registry,
                 tick_seconds: float = 1.0, stop_timeout: float = 2.0) -> None
    snapshot: HubSnapshot (property); settings: SettingsStore (property)
    def start(self) -> None
    def stop(self) -> None
    def tick(self) -> None
    def refresh(self, source: str | None = None, full: bool = False) -> Future[RefreshOutcome]
    def run_action(self, action_id: str, key: IssueKey | None = None, repo: RepoName | None = None) -> Future[ActionResult]
    def set_filters(self, filters: Filters) -> Future[None]
    def set_view_mode(self, mode_id: str) -> Future[None]
```
(step 4 adds `interval_policy` and `log_handlers` keywords; step 5 passes a real `registry` callable.)

### `app.py`

```python
def build_engine(options: HubOptions, on_snapshot: Callable[[HubSnapshot], None], *, settings_path: Path | None = None,
                 registry_provider: Callable[[], tuple[RepoRegistry, str | None]] | None = None) -> HubEngine
```
`registry_provider` is the registry seam: `None` → the step's default (`_empty_registry` in this step; step 5 switches it to `RegistryLoader().current`); tests pass a callable returning a fake `RepoRegistry`, so they never read the user's `config.toml`.
Reads `sources.SOURCES`, `cycles.CYCLES`, `rows.ROW_SELECTORS`, `assess.CONTRIBUTORS`, `view_modes.VIEW_MODES`, `columns.COLUMNS`, `links.LINK_INDEX_BUILDERS`, `groups.GROUPER`, `actions.ACTIONS`, `footer.SEGMENTS` as module attributes **at call time** (import the modules, not the names), so tests monkeypatch them.

## HOW

- Pools: `DaemonWorkers("hub-source", 4)`, `DaemonWorkers("hub-action", 2)`, `DaemonWorkers("hub-publish", 1)`; `CycleRunner` creates `DaemonWorkers(f"hub-cycle-{name}", 1)` per cycle.
- Source and action workers never publish: they hand their result to the publish worker (`self._publish_workers.submit(self._finish_source, …)`). Every publish — merges, `set_filters`, `set_view_mode`, the settings callback, the initial publish in `start()` — runs on the publish worker.
- The merge lock (`EngineState.lock`) covers only `merge` / `mark_error` / `update_*` / `record_first_seen` / `view`; `build_snapshot`, `status_rows` and all I/O run outside it. The scheduler bookkeeping (`ItemState`) uses a separate `_sched_lock`.
- `start()` sets `settings.set_on_change(self._on_settings_change)`, starts the loop thread (`daemon=True`, `while not self._stopping.wait(tick_seconds): try: self.tick() except Exception: logger.exception(...)` — an exception in one tick is logged and the loop keeps running), runs one `tick()` and submits the initial publish.
- `_publish()` never raises: an exception in `build_snapshot` (catalogue load, `status_rows`, a selector / contributor / builder / segment) is logged and the previous snapshot stays (no `on_snapshot` call for that publish).
- The finish paths on the publish worker (`_finish_source`, cycle finish, action finish) reset the scheduler bookkeeping (`ItemState.running`, the cycle's running flag, the busy row / repo slot from step 4) and resolve their futures in a `finally` block, so a failing merge or publish never leaves an item marked running or a future unresolved.
- `CycleRunner.start_due` creates a new `threading.Event` for every run it starts and passes it to `make_ctx`; `stop_empty` / `stop_all` set the event of the run in progress. A stop never carries over: after a launch toggle goes off and back on, the next run starts with an unset event.
- `stop()` (basic form; step 4 hardens it): set `_stopping`, join the loop thread, `CycleRunner.stop_all()`, `shutdown(stop_timeout)` for sources / actions / publish, `set_on_change(None)`.
- `on_snapshot` exceptions are logged, never propagated.
- `_active_keys` = keys of the last snapshot's `scope_rows` whose `selected_by` contains `"active"`; passed as `PollContext.active_keys`.

## ALGORITHM

`EngineState.merge` (one path for all producers):
```
for key, update in result.memory.items(): memory[key] = update(memory.get(key, RowMemory()))
for key, fact in result.issues.items(): keep the fact with the newer fetched_at (None = oldest)
for repo, t in getattr(result, "repo_fetched", {}).items(): drop that repo's keys absent from result.issues; repo_fetched[repo] = t; repo_errors.pop(repo); if producer and (ref := registry.by_name(repo)): repo_owner[repo] = (producer, ref.full_name)
for repo, msg in getattr(result, "repo_errors", {}).items(): repo_errors[repo] = msg; set error=msg on that repo's issue facts (values kept)
for key in result.removed_issues: issues.pop(key); every producer's row_facts.pop(key)
if producer: row_facts[producer] = dict(result.facts); global_facts[producer] = new if replace_globals else {**old, **new}   (actions: producer None, no facts)
```
`ActionResult` has no `facts` / `global_facts`: use `getattr(result, "facts", {})`.

`EngineState.mark_error(producer, message)` (failing run; values kept, only `error` set):
```
row_facts[producer][k] = replace(fact, error=message) for every k; same for global_facts[producer]
for repo, (owner, full_name) in repo_owner.items(): if owner == producer: set error=message on every issue fact whose key[0] casefolds to full_name
```
`repo_owner: dict[RepoName, tuple[str, str]]` records which producer supplies a repo's issue set and the repo's full name (set from `repo_fetched` in `merge`, full name via `registry.by_name`), so a failing `issue_cache` run greys the issue cells, not only its global facts; `mark_error` needs no registry argument.

Source run (`_start_source` → worker `_run_source` → publish worker `_finish_source`):
```
start: item.running = True; item.last_started = now; state.update_source(name, running=True, last_started=now)
worker: ctx = PollContext(registry, settings.snapshot(), snapshot, active_keys, full); try result = src.poll(ctx) except Exception as exc: err = exc
finish: outcome = ERROR
        try:
          err → state.mark_error(name, str(err)); update_source(last_error=str(err))  (partial results dropped)
          ok  → state.merge(name, result, replace_globals=False); update_source(last_ok=now, last_error=None); outcome = DONE
          self._publish()                                 # never raises (logs, keeps the previous snapshot)
        except Exception: logger.exception(...); outcome = ERROR
        finally:
          with _sched_lock: item.running = False; update_source(running=False); resolve item.waiters with outcome
          if item.rerun: full = item.rerun_full; rerun = False; rerun_full = False; waiters = next_waiters; restart the source with PollContext.full = full
        if outcome is DONE: for follower with name in follower.after and follower.enabled(settings): running → follower.rerun = True, else start it
```

`tick()`:
```
now = clock(); registry, config_error = self._registry(); settings = store.snapshot()
intervals = {s.name: s.interval for s in sources if s.enabled(settings)}
for name in scheduler.due(source_items, intervals, now): self._start_source(name, full=False)
cycle intervals = {c.name: c.interval}; CycleRunner.start_due(now, intervals, make_ctx)   # make_ctx returns None for an empty repo set → skipped
update_source(next_due=next_due(...)) for every source
```

`refresh(source, full)`:
```
names = [source] if source else enabled source names; unknown name → resolved Future(ERROR)
for each name: sub = Future(); running → item.rerun = True, item.rerun_full |= full, item.next_waiters.append(sub); else start with waiters=[sub] and PollContext.full = full
combined Future resolves when every sub resolved: ERROR if any ERROR else DONE
```

`run_action(action_id, key, repo)`:
```
action unknown → resolved Future(ActionResult(ok=False, message=f"unknown action {action_id}"))
row = snapshot scope_rows row with that key (or None); ctx = ActionContext(options, settings.snapshot(), registry, snapshot, repo)
fut = Future(); action workers run: try result = action.run(ctx, row) except Exception as exc: result = ActionResult(ok=False, message=str(exc))
publish worker: try: state.merge(None, result, replace_globals=False); self._publish()
                except Exception: logger.exception(...)
                finally: fut.set_result(result)                 # step 4 also frees the busy row / repo slot here
for name, full in result.refresh.items(): self.refresh(name, full)
```

`_on_settings_change(path, old, new)`:
```
submit a publish
shown_now = {ref.name for ref in registry.refs if settings.get(f"repos.{ref.name}.show")}
if shown_now - self._shown and an "issue_cache" source exists: self.refresh("issue_cache")
self._shown = shown_now; CycleRunner.stop_empty({c.name: cycle_repos(c.toggle, ...)})
```
`set_filters` / `set_view_mode`: `store.update(..., notify=False)`, then `return self._publish_workers.submit(self._publish)`.

`build_snapshot`:
```
shown = registry refs with settings.get(f"repos.{ref.name}.show"); keep issues whose repo casefolds into shown (Show filter)
catalogue = load_label_catalogue(); links = build_links(link_builders, issues, catalogue, registry)
raw = pre_assess(state); global_facts = all producers' globals merged + {STATUS_ROWS: Fact(raw, now)}
ctx = AssessContext(labels=catalogue, repos=registry, options, settings, me=value of ME, links, status_rows={canonical key: row (first wins)}, memory, global_facts, now)
row_facts per issue (parts = {producer: facts[key]}); mode = resolve_view_mode(view_modes, settings.get("view_mode"))
selected = run_selectors(...); scope_rows = sorted(assess_row(...) for key, sel in selected.items(), key=priority)
first_seen = {r.key: (status name or None, now) where memory's first-seen status differs}; apply_highlight → scope_rows; apply_filters(Filters.from_settings) → rows
groups = grouper.group(rows, links, issues); repos = RepoState per registry ref + registry.errors; snapshot; footer = rendered segments (by order, None skipped)
```

`pre_assess(state)`:
```
parts = every SessionPart in state.row_facts.get("sessions", {}) values
sessions = [p.session]; assessments = {p.session["folder"]: p.assessment}; to_be_deleted = {Path(p.session["folder"]).name for p if p.to_be_deleted}
preview = value of LAUNCH_PREVIEW under "issue_cache" or LaunchPreview()
return tuple(status_rows(sessions, assessments, list(preview.eligible), set(preview.needs_branch), set(preview.untrusted), to_be_deleted, repo_filter=None))
```

`cycle_repos`:
```
if options.no_launch or not settings.get(f"launch.{toggle}"): return ()
return tuple(ref.name for ref in sorted(registry.refs, key=order) if settings.get(f"repos.{ref.name}.show") and settings.get(f"repos.{ref.name}.{toggle}"))
```

Cycle finish (publish worker): in `try`: merge with `replace_globals=True` under the cycle's name; `log_lines` → `logger.info`; publish; `except Exception`: log; `finally`: `CycleRunner.mark_done(name)` and `update_cycle(running=False, last_run=now, last_error=...)`; then `refresh(name)` for each `result.refresh`. A cycle that raises → `last_error`, its previous facts stay.

## DATA

- `build_snapshot` returns `(HubSnapshot, first_seen)`; the engine stores `first_seen` via `record_first_seen` after the publish pipeline.
- `HubSnapshot.global_facts[STATUS_ROWS].value` is the raw `tuple[StatusRow, ...]` (duplicate sessions keep two rows).
- `SourceState.last_started` is set when the run starts; `next_due = last_started + interval`.

## Tests (write first; paths relative to `tests/hub/core/`)

- `test_workers.py`: result and exception reach the `Future`; one worker runs jobs FIFO; threads are daemon; `shutdown(0.1)` returns while a job blocks (release it at teardown).
- `test_state.py`: per-producer row facts replaced (absent keys gone); source globals updated, cycle globals replaced; newest issue wins (older `fetched_at` loses); `repo_fetched` replaces the repo's issue set (an issue a full refresh no longer returns drops); `repo_errors` keeps previous issues with `Fact.error`; `removed_issues` removes issue and row facts; memory updates applied; `mark_error` marks the producer's row and global facts and, for a producer that supplied `repo_fetched` (e.g. `issue_cache`), the issue facts of those repos (values kept, `error` set); issue facts of other repos and other producers' facts stay unmarked.
- `test_scheduler.py`: `due` table (never started → due; interval not elapsed → not due; running → not due; `None` interval → not due).
- `test_publish.py` (monkeypatch `publish.status_rows` and `publish.load_label_catalogue` with counting fakes): one catalogue load and one `status_rows` call per publish; catalogue loaded before link builders run (builder checks the counter); Show off drops a repo's issues and rows; `STATUS_ROWS` holds the raw tuple incl. two rows for duplicate sessions; `AssessContext.status_rows` key canonical when the session spells the repo `OWNER/Repo`; a `status_rows` row without cached `IssueData` is no row; `scope_rows` vs `rows` after a filter; empty `LinkIndex` without builders; `first_seen` recorded for a new status and re-recorded after a status change; a fake contributor (order > 100, after a fake status-setting contributor) reads `ctx.memory[key].status_first_seen_at` in the publish where the status changes from A to B: the stored pair still names A, so the contributor treats B as just seen (age 0 against `ctx.now`), never the age of A.
- `cycles/test_base.py`: `cycle_repos` D-28 table (global toggle, `no_launch`, Show, per-repo toggle, `config.toml` order).
- `test_engine_cycles.py`: fake cycle runs once per interval with that tuple and sees the registry through `CycleContext`; empty set → not run; never twice at once; second run's facts / global facts replace the first's; turning the launch toggle off via `engine.settings.update` sets the running cycle's `stop` event; turning it back on → the next run gets a fresh, unset `stop` event and runs to completion (not stopped at once).
- `test_engine_sources.py` (fake clock, `tick()` driven by the test, `tick_seconds=3600`): second run replaces per-row facts; a raising run keeps previous values, sets `Fact.error` and `SourceState.last_error`, publishes the marking, drops partial results; a fake `issue_cache`-named source whose first run returns `issues` + `repo_fetched` and whose second run raises a non-rate-limit exception (e.g. `RuntimeError`) leaves the previous issue facts in the snapshot with `Fact.error` set; `last_started` set at start; an `after=` trigger while the follower runs queues one re-run that starts when the current run ends; `refresh(src)` → DONE, failing → ERROR; `PollContext.full` from `refresh(full=True)`; `refresh(src, full=True)` while `src` is running (blocking fake poll) → the queued follow-up poll gets `PollContext.full is True`, and a later scheduled poll gets `full=False` again; every `on_snapshot` call runs on a `hub-publish` thread; `set_filters` / `set_view_mode` return futures and re-publish without a poll; `engine.settings.update("repos.x.show", …)` hides the repo's rows without a poll, switching it on calls `refresh("issue_cache")`; `AssessContext.settings` unchanged by a later `update`; a fake contributor reads a global fact; registered fake selector / link builder / footer segment appear in the snapshot; with a fake `active` selector and a fake `all_open` selector (scopes as in step 6), after `set_view_mode("all")` the next poll's `PollContext.active_keys` (recorded by the fake source) contains the `active` picks and leaves out keys only `all_open` picked; exception guards: a fake contributor that raises in one publish → the error is logged, the previous snapshot stays, the pending `refresh(src)` future resolves, and the next `tick()` polls the source again (its `ItemState.running` was reset); a `registry` callable that raises once (e.g. `OSError`) inside the loop thread (small `tick_seconds`) → logged, and a later tick still polls the source (loop thread alive).
- `test_engine_actions.py`: a fake action's `payload` reaches the future unchanged; `removed_issues` from an action removes the row; an action returning `refresh={"src": True}` makes the source poll with `full=True`; a raising action → `ok=False`.
- `test_app.py` (front-end independence): monkeypatch the registries — fake source, fake action, and a fake row selector picking every cached key (`ROW_SELECTORS` is empty until step 6); `build_engine(HubOptions(), on_snapshot, settings_path=tmp_path / "hub.json", registry_provider=lambda: (make_registry("repo"), None))`, whose `RepoRef` full name (`owner/repo`) matches the fake source's issue keys, so the Show filter keeps the issues and `RowFacts` carry a `RepoRef`; a fake front end that only uses `on_snapshot` and `run_action` receives rows and an action result; `engine.stop()` at teardown. The user's `config.toml` is never read.
