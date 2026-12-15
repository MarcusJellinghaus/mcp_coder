# Step 6 — `watch_sources` and `build_watch_engine`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`)
test-first: write the tests below, then add the functions to `hub/core/app.py`. Steps 1–5
are done (source switches, `MemorySettingsStore`, `WatchScope`). `build_engine` stays
unchanged. One commit.

## WHERE

- `src/mcp_coder/hub/core/app.py`
- New: `tests/hub/core/test_app_watch.py`

## WHAT

```python
WATCH_OVERRIDES: Mapping[str, Any] = {
    "view_mode": "active",
    "filters.show_bot": True,
    "filters.show_human": True,
    "filters.show_unassigned": True,
    "filters.show_favourites": True,
    "column_filters": {},
    "prs.unlinked": "none",
}

def pr_created_filter() -> Callable[[IssueKey, IssueData], bool]:
    """Return the PR-health filter: the issue carries the ``pr_created`` status label."""

def watch_sources(
    scope: WatchScope, *, clock: Callable[[], datetime] = utc_now
) -> list[FactSource]:
    """Return fresh source instances for a watch engine (no ``CpuSource``)."""

def build_watch_engine(
    on_snapshot: Callable[[HubSnapshot], None],
    *,
    settings_path: Path | None = None,
    registry_provider: RegistryProvider | None = None,
    sources: Sequence[FactSource] | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> tuple[HubEngine, WatchScope]:
    """Build a headless, read-only engine (D-31); call ``scope.set_keys`` before ``start``."""
```

## HOW

- `pr_created_filter`: the label name comes from
  `build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]["pr_created"]`
  (as `pr_health.py` reads it), resolved once when called.
- `watch_sources` builds, in this order: `IssueCacheSource(keys=scope.keys,
  launch_preview=False)`, `SessionsSource()`, `RateLimitSource(clock=clock)`,
  `PrHealthSource(clock=clock, keys=scope.keys, select=pr_created_filter())`,
  `JenkinsSource(clock=clock)` (its only construction site; the stall threshold of
  #1873 / #1876 goes here), `BuildRefreshSource(clock=clock, keys=scope.keys)`.
  `keys` + `select` together give "watched and at status-10".
- `build_watch_engine`:
  - The overrides must be applied before `HubEngine(...)`: the engine reads `view_mode`
    in its constructor, and no change callback exists yet.
  - No `start_writer`, no `ExitStack`, no `instance` lock, no `log_handlers`.
  - Selectors, contributors, view modes, columns, link builders, grouper and footer
    segments come from the same registries as `build_engine`; `cycles=[]`, `actions=[]`,
    `options=HubOptions()`, `interval_policy=BudgetIntervalPolicy()`, `clock=clock`.
  - Docstring: call `scope.set_keys(keys)` before `engine.start()`; `start()` still lowers
    the root logger level and installs the warn-once filter, console output goes to
    stderr; with no log handlers, settings notices go to the console only.

## ALGORITHM

```
store = MemorySettingsStore(settings_path or default_settings_path())
for path, value in WATCH_OVERRIDES.items(): store.update(path, lambda _old, v=value: v)
registry = registry_provider or RegistryLoader().current
scope = WatchScope(store, registry)
engine = HubEngine(sources=list(sources) if sources is not None else watch_sources(scope, clock=clock),
                   cycles=[], actions=[], settings=store, registry=registry, ...)
return engine, scope
```

## DATA

`(HubEngine, WatchScope)`; the engine is not started.

## Tests (`test_app_watch.py`)

Use `FakeSource`, `FakeClock`, `wait_for` (`tests/hub/fakes.py`), `issue_facts`,
`make_registry` (`tests/hub/builders.py`).

- Headless engine: write a `hub.json` (e.g. `view_mode: "all"`, no `settings_version`),
  record its bytes and the folder's file list and the root logger's handlers. Build with
  `sources=[FakeSource(result=SourceResult(issues=issue_facts(1)))]`, registry `repo`,
  `FakeClock`; `scope.set_keys([("owner/repo", 1)]) == frozenset()`; `start()`,
  `clock.advance(...)`, `tick()`; wait for a snapshot with a row for `("owner/repo", 1)`.
  Assert: `snapshot.view_mode.id == "active"`, `snapshot.cycles == {}`,
  `run_action("open_issue", key=...)` → `ok is False`, `engine.log_handlers == {}`, root
  handlers unchanged. After `stop()`: `hub.json` bytes and the file list unchanged.
- Runtime `set_keys`: registry `a`, `b`; a `FakeSource` named `issue_cache` (long
  interval); `set_keys([("owner/a", 1)])`, `start()`, wait for one poll; then
  `set_keys([("owner/a", 1), ("owner/b", 2)])` → a second `issue_cache` poll,
  `favourites.local` lists both, `repos.b.show` is true, `scope.keys()` has both.
- Closed watched issue survives a full refresh (engine level): registry `repo`,
  `sources=[IssueCacheSource(keys=scope.keys, launch_preview=False)]` with the `g2`
  fixture of `tests/hub/core/sources/test_issue_cache.py` (imported as in step 1);
  `set_keys([("owner/repo", 1)])`, `start()`. `G2.cached` is static, so patch
  `issue_cache.build_cached_issues_by_repo` with a test function that records the call and
  returns issue 1 (closed) only when `extra_issues` lists it, as the real full refresh lists
  open issues only;
  call `engine.refresh("issue_cache", full=True).result()` and wait for the publish →
  `("owner/repo", 1)` is in `engine.snapshot.issues` with state `closed`.
- `watch_sources(scope)`: types in the order above, no `CpuSource`, fresh instances (not
  the objects in `sources.SOURCES`).
- `pr_created_filter()`: true for an issue with the `pr_created` label name, false for
  another status.
