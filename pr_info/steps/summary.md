# Summary — Hub core: engine, extension points and status rules (Qt-free) (#1569)

Epic #1561, step H1a. Read first: the issue #1569 (source of truth for every rule), `docs/hub/data-model.md`, `docs/hub/architecture.md`.

## Goal

`mcp_coder.hub.core` builds a `HubSnapshot` from the real issue cache, the bundled `labels.json`, `config.toml`, `hub.json` and the vscodeclaude sessions file, on worker threads, without Qt and without importing `cli`. It offers every extension point the later hub steps (H1b, F1–F14) plug into. The usable result is an opt-in real-data probe that prints the rows `vscodeclaude status` shows, as the hub will show them.

## Architecture / design changes

### New package layout (all Qt-free)

```
hub/core/
  model.py          core value types (keys, Fact, PartKey/CellKey, RowFacts, RowView, GroupNode, LinkIndex, ViewMode,
                    AssessContext, HubSnapshot, *State, FooterItem, Attention, HoldReason, CellMap)
  memory.py         RowMemory, PendingLabel (engine-owned per-issue memory)
  options.py        HubOptions
  settings.py       Settings (frozen snapshot), SettingsStore (hub.json: defaults, atomic write, corrupt-file fallback)
  labels.py         StatusInfo, LabelCatalogue, load_label_catalogue()
  repos.py          RepoName, RepoRef, RepoRegistry, RegistryLoader (config.toml, mtime rebuild)
  results.py        SourceResult, CycleResult, ActionResult, RefreshOutcome, MemoryUpdate
  links.py          LINK_INDEX_BUILDERS, build_links()
  view_modes.py     VIEW_MODES (Active, All), resolve_view_mode(), apply_highlight()
  filters.py        Filters, apply_filters()
  groups.py         Grouper protocol, FlatGrouper, GROUPER
  ui_registry.py    ToolbarToggle, MenuEntry, TOOLBAR_TOGGLES, MENU_ENTRIES, apply_toggle()
  settings_ui.py    RepoSetting, REPO_SETTINGS
  log_handlers.py   LogHandlerSpec, LOG_HANDLERS, build_log_handlers()
  detection_lock.py DETECTION_LOCK (shared with F1)
  warn_once.py      WarnOnceFilter + install/remove on the G2 loggers of the sessions path
  workers.py        DaemonWorkers (queue + daemon threads → Future)
  scheduler.py      due() — pure "which items run now"
  state.py          EngineState — merge lock, merge(), mark_error(), busy / repo slots
  staleness.py      is_stale(), global_stale(), row_stale() — pure staleness rules
  publish.py        build_snapshot() — the publish pipeline incl. the pre-assess pass (STATUS_ROWS)
  engine.py         HubEngine, IntervalPolicy, DefaultIntervalPolicy
  engine_cycles.py  CycleRunner — one worker + stop event per cycle (keeps engine.py under the size limit)
  app.py            build_engine()
  sources/   base.py (FactSource, PollContext) · issue_cache.py · sessions.py · __init__.py (SOURCES)
  cycles/    base.py (Cycle, CycleContext, cycle_repos()) · __init__.py (CYCLES = [])
  rows/      base.py (RowSelector, run_selectors()) · basic.py (active, all_open) · __init__.py (ROW_SELECTORS)
  assess/    base.py (RowContributor, RowDraft, assess_row()) · status.py · next_action.py · __init__.py (CONTRIBUTORS)
  columns/   base.py (ColumnSpec) · basic.py (Issue, Title, Repo, Status, Next Action) · __init__.py (COLUMNS)
  actions/   base.py (Action, ActionContext, applicable_actions()) · refresh.py (refresh, full_refresh) · __init__.py (ACTIONS)
  footer/    base.py (FooterSegment) · basic.py (last_fetch, engine_state) · __init__.py (SEGMENTS)
```

**Import order (no cycles):** leaves `repos`, `labels`, `options`, `settings`, `memory` → `model` (re-exports `RepoName`, `RepoRef`, `StatusInfo`) → `results` → stage modules and `*/base.py` → feature modules (`*/basic.py`, sources, contributors) → `state`, `publish`, `engine` → `app`. Every registry follows one rule: types live in `<pkg>/base.py`, the list lives in `<pkg>/__init__.py` and imports the feature modules. A feature registers by adding a module plus one list entry.

### Runtime model

- **Pipeline per publish** (in `publish.build_snapshot`, pure apart from reading `labels.json`): Show filter → `load_label_catalogue()` (once) → link-index builders → pre-assess pass (`status_rows` → `STATUS_ROWS` global fact) → `AssessContext` → row selectors of the scope → `assess_row` → first-seen statuses → `apply_highlight` → `apply_filters` → grouper → footer → `HubSnapshot`.
- **Threads:** one scheduler loop thread calls `HubEngine.tick()` about once a second; `DaemonWorkers` pools: sources (4), one per cycle, actions (2), publish (1, FIFO). Every merge and publish runs on the publish worker; callers get futures and never block. Daemon threads mean a hung worker never blocks interpreter exit; `stop()` joins cycles fully, others up to a short timeout.
- **One merge path:** `EngineState.merge(producer, result)` handles source, cycle and action results alike (memory updates, replacement issues with newest-read-wins, `removed_issues`, per-producer row facts replaced, global facts replaced for cycles / updated for sources, busy cleared). A failing run calls `mark_error(producer, message)`.
- **Storage by producer:** row facts and global facts are stored per producer name, so the part → source map needed for staleness is the storage itself (`LAUNCH_PREVIEW` and `me` live under `issue_cache`).
- **Scheduling:** `scheduler.due()` is a pure function of item states, the clock, the policy intervals and the rate-limit pause; the policy is re-evaluated on every tick. Tests call `tick()` with a fake clock.
- **Settings:** one `SettingsStore` (exposed as `engine.settings`) with a single change callback set by the engine; contributors, sources, cycles and actions get an immutable `Settings` snapshot.
- **Row facts:** a source's row facts are stored under the source's name (`SESSIONS = PartKey("sessions")`); global parts carry their own names (`LAUNCH_PREVIEW`, `me`, `sessions_summary`, `STATUS_ROWS`).

### Deliberate small additions (documented in data-model.md in step 8)

- `HubSnapshot.paused_until: datetime | None` and `HubSnapshot.config_error: str | None` — feed the `engine_state` footer segment (rate-limit pause, unparseable `config.toml`).
- `SourceResult.repo_errors: Mapping[RepoName, str]` — the `issue_cache` source reports `failed_repos` / missing repos; repos in `repo_fetched` have their issue set replaced.
- `SESSIONS_SUMMARY: PartKey[int]` global fact of the `sessions` source — lets the pure `next_action` contributor tell "sessions never succeeded / in error" (`sessions unknown`).
- The `active` selector picks every `status_rows` key with cached `IssueData` (session rows and launch rows): required by the probe's ⊆ assertion.

### KISS decisions

- One `DaemonWorkers` class for every pool, no `ThreadPoolExecutor` subclassing.
- Pure `due()` + `tick()` instead of a timer heap.
- One merge function; no per-kind merge paths.
- `Settings.get(dotted_path, default)` instead of per-key accessors; defaults in one `DEFAULTS` dict (`repos.*` wildcard).
- Spec-style registries are frozen dataclasses with callables; protocols only where the issue names one (`FactSource`, `Cycle`, `RowContributor`, `Grouper`, `IntervalPolicy`).
- Few, larger feature modules (`columns/basic.py`, `actions/refresh.py`, `footer/basic.py`, `rows/basic.py`).
- No alias spellings for `build_assessments`' cache dict: parity with `vscodeclaude status`.

## Files

### Created

- `src/mcp_coder/hub/core/`: `model.py`, `memory.py`, `options.py`, `settings.py`, `labels.py`, `repos.py`, `results.py`, `links.py`, `view_modes.py`, `filters.py`, `groups.py`, `ui_registry.py`, `settings_ui.py`, `log_handlers.py`, `detection_lock.py`, `warn_once.py`, `workers.py`, `scheduler.py`, `state.py`, `staleness.py`, `publish.py`, `engine.py`, `engine_cycles.py`, `app.py`
- `src/mcp_coder/hub/core/sources/`: `__init__.py`, `base.py`, `issue_cache.py`, `sessions.py`
- `src/mcp_coder/hub/core/cycles/`: `__init__.py`, `base.py`
- `src/mcp_coder/hub/core/rows/`: `__init__.py`, `base.py`, `basic.py`
- `src/mcp_coder/hub/core/assess/`: `__init__.py`, `base.py`, `status.py`, `next_action.py`
- `src/mcp_coder/hub/core/columns/`: `__init__.py`, `base.py`, `basic.py`
- `src/mcp_coder/hub/core/actions/`: `__init__.py`, `base.py`, `refresh.py`
- `src/mcp_coder/hub/core/footer/`: `__init__.py`, `base.py`, `basic.py`
- `tests/hub/`: `conftest.py` (shared fixtures; pytest applies it to every subfolder) and `test_real_data_probe.py` (path fixed by the issue)
- `tests/hub/core/` mirroring `src/mcp_coder/hub/core/`: `test_<module>.py` for `hub/core/<module>.py`, and `tests/hub/core/<pkg>/test_<module>.py` for `hub/core/<pkg>/<module>.py` (e.g. `tests/hub/core/sources/test_issue_cache.py` for `hub/core/sources/issue_cache.py`). `engine.py` is tested by several `tests/hub/core/test_engine_<topic>.py` files. Every new test folder gets an `__init__.py` (basenames such as `test_base.py` / `test_basic.py` repeat across folders). Exact paths per step.

### Modified

- `vulture_whitelist.py` (fields / protocol slots kept for later steps)
- `pyproject.toml` (marker `hub_probe_integration`)
- `.claude/CLAUDE.md`, `.github/workflows/ci.yml`, `.run/pytest in tests - just unit tests.run.xml`, `tools/get_pytest_performance_stats.bat`, `tools/ci_coverage_summary.py` (marker exclusion)
- `docs/hub/data-model.md`, `docs/hub/architecture.md` (deviations listed in the issue, plus the additions above)

No change to `workflows/vscodeclaude`, `.importlinter` or `tach.toml`.

## Steps

1. Core model, options, settings store, label catalogue, registry types, result types, protocols and empty registries.
2. Pure stages: view modes + highlight, `assess_row`, filters, `FlatGrouper`, selector runner; shared fixtures in `tests/hub/conftest.py`.
3. Engine (a): workers, state / merge, scheduler, publish pipeline with pre-assess pass, refresh / actions / filters / view mode futures, cycles with the repo-set rule, `build_engine`, front-end independence test.
4. Engine (b): rate-limit pause, interval policy, staleness, busy rows / repo slots, log handlers, `stop()` with hung workers.
5. Repo registry loader and the `issue_cache` source.
6. `sessions` source (detection lock, warn-once), `active` / `all_open` selectors, `status` / `next_action` contributors.
7. Columns, refresh actions, footer segments, toolbar toggles, menu entries, Show repo setting.
8. Real-data probe, marker lists, docs.

## Checks for every step

`run_pylint_check`, `run_pytest_check` (fast unit run from `.claude/CLAUDE.md`), `run_mypy_check`, `run_lint_imports_check`, `run_tach_check` (#1562's contracts unchanged), `run_vulture_check` (add whitelist entries for slots kept for later steps), `check_file_size` (max 750 lines), `run_format_code` before the commit.
