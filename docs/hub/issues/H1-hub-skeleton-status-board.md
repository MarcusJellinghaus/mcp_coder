<!--
title: Hub skeleton and status board (mcp-coder hub)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: H1
depends_on: [G0, G2, MW2]
blocks: [F1, F2, F3, F4, F5, F6, F7, F8, F14, T1]
-->

**Blocked by** {{G0}}, {{G2}}, {{MW2}} (`file_lock`). Part of epic {{EPIC}} (step H1).

## Purpose

`vscodeclaude status` is a one-shot table refreshed by a `.bat` loop. After this issue, `mcp-coder hub` opens one PySide6 window that lists every active issue of all configured repos, refreshes itself without blocking, and says per row what happens next and why. It replaces `vscodeclaude status` for day-to-day use.

This is the epic's bottleneck: it defines the extension points every Wave 2 step plugs into. The interfaces below are the contract; F-steps are written against them.

## Scope

### Packaging, CLI, contracts

- `pyproject.toml`: extra `hub = ["PySide6>=6.6"]`; `pytest-qt` in `test`; `hub` added to `dev`. Marker `hub_ui_integration` in `[tool.pytest.ini_options] markers`, added to the fast-run exclusion in `.claude/CLAUDE.md` and `.github/workflows/ci.yml` (plus a CI job that runs it with `QT_QPA_PLATFORM=offscreen`). mypy override for `PySide6.*` if stubs are missing.
- `cli/commands/hub.py` → `execute_hub(args)`; parser `add_hub_parser` next to `add_icoder_parser` in `cli/interactive_parsers.py`; entry in `cli/command_catalog.py` and `cli/main.py`. The command imports `mcp_coder.hub.ui` lazily (`# noqa: PLC0415  # optional extra`, as `cli/main.py` does for startup imports); `ImportError` for `PySide6` → exit 1 with `Install with: pip install "mcp-coder[hub]"` (format of `llm/providers/langchain/_product.py`).
- **Thin CLI, implement pattern** (D-24; reference `execute_implement` → `run_implement_workflow`, counter-example `cli/commands/icoder.py`): `execute_hub(args)` builds `HubOptions` and makes one call, `hub.ui.run_hub(options) -> int`, returning its exit code. No engine, source, settings or logging wiring in `cli`.
- `HubOptions` (`hub/core/options.py`, frozen dataclass, plain fields): `no_launch: bool` (H1); F11 adds `minimized`. The global `--log-level` already exists on every command and is applied by `cli/main.py`; nothing hub-specific.
- **Flags** (D-26): only "this run differs from saved settings". `--no-launch`: Launch interactive and Launch bot off for this run, not saved (view-only hub for debugging or a second machine); H1 parses it, {{F1}} and {{F4}} honour it. Not added: `--repo` (per-repo Show toggle), `--settings PATH` (tests inject the path), `--headless` (D-27).
- Contracts, packages and `tach.toml` come from {{G0}}. H1 adds only the two `ignore_imports` lines G0 can't (an unmatched ignore fails the contract), in the commit that adds the imports: `mcp_coder.cli.commands.hub -> mcp_coder.hub.ui` in `layered_architecture` (icoder pattern) and `mcp_coder.hub.ui.** -> PySide6` in `pyside6_library_isolation`.
- `mcp_coder/mcp_workspace.py` shim re-exports MW2's `file_lock` (D-29); the hub never imports `mcp_workspace` directly.

### Core model (`hub/core/model.py`, no Qt)

The types and their fields are specified in [data-model.md](../data-model.md) (§1 keys, §3 layers and typed parts, §4.10 `RowView`, §4.11 `HubSnapshot`); H1 implements them as written there. Summary:

```python
IssueKey = tuple[str, int]                     # (repo_full_name, number); canonical spelling from the repo registry

@dataclass(frozen=True)
class Fact(Generic[T]):                         # one source's knowledge of one issue
    value: T | None                             # None without error = source found nothing
    fetched_at: datetime | None
    error: str | None = None                    # set → UI greys cells reading it (N-01)

@dataclass(frozen=True)
class PartKey(Generic[T]): name: str            # declared in the feature's source module, e.g. SESSIONS
@dataclass(frozen=True)
class CellKey(Generic[T]): name: str            # declared in the contributor's module, e.g. PINNED (F11)

@dataclass(frozen=True)
class RowFacts:
    key: IssueKey; repo: RepoRef; issue: Fact[IssueData]
    def get(self, key: PartKey[T]) -> Fact[T] | None: ...   # None = part does not apply

@dataclass(frozen=True)
class AssessContext:                            # built once per publish
    labels: LabelCatalogue; settings: Settings; repos: RepoRegistry
    me: str | None                              # get_authenticated_username(), cached per process
    links: LinkIndex                            # data-model §3 layer 2a; H1 ships it with an empty graph, F5 fills it
    memory: Mapping[IssueKey, RowMemory]        # engine-owned; pending_label, first-seen times, last build, busy
    now: datetime

class Attention(IntEnum): NONE = 0; YELLOW = 1; RED = 2; DARK_RED = 3

@dataclass(frozen=True)
class RowView:                                  # what front-ends render; fields: data-model §4.10
    key: IssueKey; repo_name: str; title: str; url: str
    selected_by: tuple[str, ...]                # row selectors that picked the row (R-15 "listed because")
    context: bool                               # not picked by the `active` selector: no next action
    status: StatusInfo | None                   # resolved once by the status contributor (overlay or labels)
    category: Literal["human_action", "bot_pickup", "bot_busy"] | None
    assignment: Literal["me", "other", "none"]
    attention: Attention; attention_reasons: tuple[str, ...]
    held: bool; hold_reasons: tuple[HoldReason, ...]
    next_action: str; why: tuple[str, ...]; inline_action: str | None
    cells: CellMap                              # values under CellKey[T]; row.cell(PINNED) -> bool | None
    priority: tuple[Any, ...]; stale: frozenset[str]
    next_to_pick: bool                          # key in links.next_to_pick (empty until F5)
    dimmed: bool                                # set by the view mode's highlight; the only row greying (D-04)
    busy: str | None

@dataclass(frozen=True)
class HubSnapshot:                              # fields: data-model §4.11
    issues: Mapping[IssueKey, IssueData]        # every cached issue of the shown repos (context facts)
    links: LinkIndex
    view_mode: ViewMode                         # scope + highlight (data-model §3)
    scope_rows: tuple[RowView, ...]             # rows of the scope before the filter stage (F8's value lists)
    rows: tuple[RowView, ...]                   # scope_rows that pass the filters; nothing else is rendered
    groups: tuple[GroupNode, ...]               # the tree every front-end renders (grouper output)
    footer: tuple[FooterItem, ...]
    repos: Mapping[str, RepoState]; sources: Mapping[str, SourceState]
    notifications: tuple[Notification, ...]; taken_at: datetime
```

Pipeline per publish (data-model §3): merge source results → update `RowMemory` → `LinkIndex` → row selectors of the view mode's scope → `assess_row` → highlight stage → filter stage → grouper → `HubSnapshot`.

### Extension points

| Point | Module | Interface | H1 registers |
|---|---|---|---|
| Fact sources | `hub/core/sources/__init__.py` (`SOURCES`) | `FactSource` protocol: `name`, `cost: Literal["github", "local"]`, `interval: timedelta`, `enabled(settings) -> bool`, `poll(ctx: PollContext) -> SourceResult`. `PollContext` = repos, settings, current snapshot, `full: bool`. `SourceResult` = `facts: dict[IssueKey, Fact[T]]` under the source's own `PartKey[T]`, `issues: dict[IssueKey, IssueData] \| None` (context facts; `issue_cache` only), `global_facts` under footer `PartKey`s, `repo_fetched: dict[str, datetime]`. Sources never change GitHub, Jenkins or sessions; the only files they write are the shared caches they refresh. | `issue_cache`, `sessions` |
| Row selectors | `hub/core/rows/__init__.py` (`ROW_SELECTORS`) | `RowSelector(name, order, scopes: frozenset[Scope], select(snapshot_issues, ctx) -> set[IssueKey])`: which cached issues become rows; the engine runs only the selectors whose `scopes` contain the view mode's scope. A row not picked by `active` is a context row (`RowView.context`). Selectors read `snapshot.links`; the names of the selectors that picked a row go into `RowView.selected_by`. | `active` (every scope: open past status 01, status 01 assigned to me, every tracked session's issue incl. closed); `all_open` (scope `all`: every open cached issue of the shown repos) |
| View modes | `hub/core/view_modes.py` (`VIEW_MODES`) | `ViewMode(id, label, order, scope: Literal["active", "groups", "all"], highlight: Literal["colours", "active", "next"])` (data-model §3, D-04). H1 renders them as one toolbar list; the choice is saved in `hub.json` `view_mode`; an unknown saved id falls back to Active. The highlight stage implements all three highlights (`next` reads `links.next_to_pick`, empty until F5). | Active (`active` + `colours`), All (`all` + `colours`) |
| Cycles | `hub/core/cycles/__init__.py` (`CYCLES`) | `Cycle` protocol: `name`, `interval: timedelta`, `toggle: Literal["interactive", "bot"]`, `run(ctx: CycleContext) -> CycleResult`. `CycleContext` = enabled repos, options, settings, current snapshot, `stop: threading.Event`. The engine computes the enabled repo set by one rule (D-28: global `launch.<toggle>`, no `--no-launch`, `repos.<name>.show` and `repos.<name>.<toggle>`) and calls `run` once per interval with it; it skips the run when the set is empty, never runs a cycle twice at once, and sets `stop` on `stop()` or when the toggle goes off. `CycleResult(log_lines, refresh: tuple[source names], label_writes)`. | none (F1, F4 register) |
| Row assessment | `hub/core/assess/__init__.py` (`CONTRIBUTORS`) | `RowContributor` protocol: `name`, `order: int`, `contribute(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None`. Pure; `assess_row()` applies them by `order`; attention is the max, `why` lines append. `AssessContext` as above (data-model §3), built once per snapshot. | `status` (100: resolves the status once, `RowMemory.pending_label` else cached labels; every later contributor reads the resolved status), `next_action` (300) |
| Columns | `hub/core/columns/__init__.py` (`COLUMNS`) | `ColumnSpec(id, header, order, width, default_visible: bool, text: RowView → str, sort_key, background → hex \| None, tooltip → str \| None, double_click: action id \| None, filter_values: RowView → Iterable[str] \| None)`. Pure functions in `hub.core`, table-tested without a display; `hub.ui` only maps them to Qt roles. | Issue, Title, Repo, Status, Next Action |
| Actions | `hub/core/actions/__init__.py` (`ACTIONS`) | `Action(id, label, order, scope: "row" \| "global", applies(row \| None, snapshot) -> bool, run(ctx, row) -> ActionResult, inline: bool, confirm: str \| None, long_running: bool = False)`. `run` executes on a worker thread; `long_running` actions (e.g. F9's merge, which can wait minutes for CodeQL) run on a separate single-thread executor so they never starve sources; `ActionResult(ok, message, refresh: tuple[source names])`. H1 renders the context menu (every applicable action, registry order) and the inline button (the applicable `inline` action with the lowest `order`) from this list. | `refresh`, `full_refresh`, `open_config`, `run_verify` |
| Toolbar, menus | `hub/core/ui_registry.py` (`TOOLBAR_TOGGLES`, `MENU_ENTRIES`) | `ToolbarToggle(id, label, order, key: hub.json path)` — global checkboxes next to the filters; `MenuEntry(menu, id, label, order, action id)`. Qt-free; H1 renders them. | view mode list (from `VIEW_MODES`); Show bot / human / unassigned toggles; Refresh, Full refresh, Open config, Run verify, Repos… entries |
| Docks, UI extensions | `hub/ui/extensions/__init__.py` (`DOCKS`, `UI_EXTENSIONS`) | `DockSpec(id, title, order, factory(window, bridge) -> QWidget, default_visible)` (a View menu entry per dock); `UiExtension(id, install(window, bridge, app))` for window-level add-ons. Qt-side. | none (F6 log dock, F11 tray) |
| Grouping | `hub/core/groups.py` (`GROUPER`) | `Grouper` protocol: `group(rows: Sequence[RowView], links: LinkIndex) -> list[GroupNode]`; `GroupNode(key: GroupKey, label, row: RowView \| None, children: list[RowView], summary: str \| None)` with a key stable across snapshots (data-model §1). One level deep; stored in `HubSnapshot.groups`. Sorting applies within each group and among top-level nodes. After any grouper, the engine lifts rows whose `PINNED` cell is set (F11's favourites) into a top "Favourites" group. | `FlatGrouper` (every row top-level); F5 replaces it |
| Repo settings | `hub/core/settings_ui.py` (`REPO_SETTINGS`) | `RepoSetting(id, label, order, kind: "toggle" \| "readonly" \| "link" \| "button", key: hub.json path \| None, value: (repo, settings) -> Any, action id \| None)`. H1 builds the repo settings dialog shell (one row per configured repo) from the list. | none (F1 adds Show / Launch interactive / `auto_merge`, F4 Launch bot, F12 extras) |
| Footer | `hub/core/footer/__init__.py` (`SEGMENTS`) | `FooterSegment(id, order, render(snapshot) -> FooterItem \| None)`; `FooterItem(text, tooltip, attention)`. | `last_fetch`, `engine_state` |
| Poll interval | `hub/core/engine.py` | `IntervalPolicy` protocol: `interval_for(source, snapshot) -> timedelta \| None` (`None` = paused). Default returns `source.interval`. | default policy |
| Settings | `hub/core/settings.py` | `SettingsStore.get(key, default)` / `update(key, fn)`; each feature owns one top-level key of `hub.json`; unknown keys survive a save. Toggle schema (D-28), owned by H1: `repos.<name>` = `{show, interactive, bot}` (show defaults on, the others off), `launch` = `{interactive, bot}` (off). | `view_mode`, `filters`, `column_filters`, `table`, `window`, `repos`, `launch` |

A feature registers by adding its module and one entry to the list; `order` fixes position, so parallel steps don't conflict. H1 owns the main window; no feature step edits it.

### Engine (`hub/core/engine.py`)

- `HubEngine(sources, cycles, contributors, grouper, actions, segments, settings, on_snapshot, interval_policy, executor=None, clock=...)`; `start()`, `stop()`, `refresh(source=None, full=False) -> Future`, `run_action(action_id, key=None) -> Future[ActionResult]`, `set_filters(filters, column_filters)` and `set_view_mode(mode_id)` (both saved to `hub.json`), `snapshot` property.
- One scheduler thread submits due sources and cycles to a `ThreadPoolExecutor` (≈4 workers); neither runs twice at once; `long_running` actions use a separate single-thread executor. Each result is merged under a lock; then row selectors → `assess_row` → highlight stage → filter stage → grouper, and the new `HubSnapshot` goes to `on_snapshot` (D-18). Filter and view-mode changes re-run these stages without a poll. **Cost rule** (data-model §3): every row of the scope gets the cheap contributors; expensive sources (PR health, Jenkins builds, sessions) cover only rows the `active` selector picks, in every mode; All adds no GitHub call (the issue cache already holds every open issue). Failures set `Fact.error` / `SourceState.last_error`; old facts stay.
- `GitHubRateLimitError` (via `workflow_utils.rate_limit.as_rate_limit`) from a `github` source pauses all `github` sources until `reset_at` (5 min if unknown) and logs `log_rate_limit_stop` once.
- **Wiring lives in `hub.core`** (D-24): a factory `build_engine(options: HubOptions, on_snapshot, *, settings_path=None) -> HubEngine` (e.g. `hub/core/app.py`) takes the single-instance lock, adds the hub log handler, loads `hub.json`, and builds the engine from the registries. `options` reaches cycles through `CycleContext.options`, so F1 / F4 can honour `no_launch`. A Textual front end reuses the factory. `hub.ui.run_hub(options) -> int` only creates the `QApplication` and window around it, connects the Qt bridge, starts the engine and runs the event loop.

### Sources and assessment

- **`issue_cache`** (GitHub, default 3 min, D-08): per shown repo (`repos.<name>.show`; Show off = paused, D-28), G2's `build_cached_issues_by_repo` with session issue numbers as `additional_issues`; `full=True` → `force_refresh=True`; last fetch from `get_issue_cache_last_checked`. `get_all_cached_issues` swallows non-rate-limit errors and returns the stale cache, so a repo counts as stale when its `last_checked` is older than 3 × the poll interval (data-model §5.4); there is no per-repo error text. Returns every cached issue as context facts (`SourceResult.issues`). Launch preview: the eligible-issue / untrusted-key part of G2's `collect_status` (unchanged; cost: one uncached body-trust GraphQL call per launchable issue without a session, as `vscodeclaude status` today).
- **`active` row selector**: open issues past status 01, status-01 issues assigned to me (`get_authenticated_username`), and every session issue `status_rows` lists (closed ones included, so cleanup stays visible).
- **Repo registry** `hub/core/repos.py` (data-model §1): one `RepoRef` per configured repo; every source maps section names and `owner/repo` through it.
- **`sessions`** (local, 10 s): G2's strict sessions loader (raises on a read or parse error → `Fact.error`, never an empty store) + `build_assessments(sessions, cached_issues_by_repo, fetch_missing=False)` (G2) from the current snapshot's issue facts, which include every session issue; a missing one gives unknown facts, never a GitHub call. Part `SESSIONS: PartKey[tuple[SessionPart, ...]]`; 2+ sessions for one issue (folders in `.to_be_deleted` not counted) → dark red reason. Read-only: never `apply_assessments`.
- **`status` contributor**: resolves the status once (data-model §4.3): `RowMemory.pending_label` if set, else the cached `status-*` labels; `StatusInfo` from `labels.json` via `load_labels_config(get_labels_config_path())` (colour, description, category), loaded once into the label catalogue (`load_labels_config` re-reads the file on every call); 2+ or unknown status labels → `None` plus a dark red reason. `category` and `assignment` (`me` / `other` / `none`) are separate fields; the Show bot / human / unassigned filters combine them.
- **`next_action` contributor**: reuses G2's `status_rows` (the row and next-action rules extracted from `display_status_table`, incl. skipping `.to_be_deleted` folders and closed issues without folder or live session); new: hub wording next to `ACTION_DISPLAY`, bot rows "bot: waiting" / "bot: running". `why` = `SessionAssessment.to_explain()` lines plus Folder, Git and VS Code state (D-03).
- **`all_open` row selector** (scope `all`): every open cached issue of the shown repos, as context rows.
- **Highlight stage** `hub/core/view_modes.py` (pure): `apply_highlight(rows, mode, links)` sets `RowView.dimmed` (`colours` none; `active` the context rows; `next` rows outside `links.next_to_pick`). The only source of row greying (D-04).
- **Filter stage** `hub/core/filters.py` (pure): `apply_filters(rows, filters, column_filters, columns) -> tuple[RowView, ...]` drops rows failing Show bot / human / unassigned or `row_passes(row, column_filters, columns)` (excluded values per column, `hub.json` `column_filters`, via `ColumnSpec.filter_values`; F8 adds the UI that edits them). Filters hide, never grey (D-04). Rows with the `PINNED` cell (F11) skip the Show filters. Input goes to `HubSnapshot.scope_rows`, output to `rows`.

### UI (`hub/ui/`)

- `adapter.py`: `QtSnapshotBridge(QObject)` with `snapshot_ready = Signal(object)`; `on_snapshot` emits it (queued to the UI thread).
- `main_window.py` (owned by H1; features only register): toolbar with the view mode list from `VIEW_MODES` and the toggles from `TOOLBAR_TOGGLES` (filter checkboxes; F1 / F4 add the global Launch toggles); menus from `MENU_ENTRIES`; tree (`QAbstractItemModel`, one level, fed by `GROUPER`; a `QSortFilterProxyModel` only sorts within groups — filtering is the core's); column roles mapped from `COLUMNS`; the row context menu listing every applicable `ACTIONS` entry; the inline action as a button in the Next Action cell, painted by a `QStyledItemDelegate` (click via `editorEvent`), never a widget per row (`setIndexWidget`); docks from `DOCKS` (View menu) and `UI_EXTENSIONS`; repo settings dialog from `REPO_SETTINGS` (menu "Repos…"); footer from `SEGMENTS`. Stale cells are greyed; `dimmed` rows are greyed (nothing else greys a row). **Incremental model updates**: a new snapshot is diffed against the model by `GroupKey` / `IssueKey` → `beginInsertRows` / `beginRemoveRows` for added / removed nodes, `dataChanged` for changed rows; no `beginResetModel` per snapshot (selection, scroll and expansion survive). Double-click on a cell runs its `ColumnSpec.double_click` action through the registry when it applies (F7, F2, F3 set the ids).
- View mode, sort column/order, column widths and geometry saved to `hub.json` on change / close.

### Settings, logging, instance

- `hub.json` = `get_user_app_data_dir("mcp_coder") / "hub.json"` (`utils/user_app_data` shim), atomic write. Toggle schema as above; `repos.<name>.show` defaults to on (toggle entry registered by F1).
- Log file `<app data>/logs/hub.log`: `RotatingFileHandler` (5 MB × 3) added by `build_engine` (`hub.core`), not by `execute_hub`; upstream `setup_logging` only writes a plain `FileHandler`.
- Single instance (N-05): `hub/core/instance.py` holds `<app data>/hub.lock` through MW2's `file_lock` (non-blocking; released when the process dies, D-29); a second start exits 1 with "hub already running". Bringing the first window forward (`QLocalServer`) only if cheap.
- **Open config**: opens `get_config_file_path()` with the OS default app; the repo registry is rebuilt when the file's mtime changes (checked at each issue poll). **Run verify**: `[sys.executable, "-m", "mcp_coder", "verify"]` through `utils.subprocess_runner.execute_command` on a worker; output shown in a read-only dialog (the hub may not import `cli`).

### Testing (architecture §8)

- `hub.core`: table tests for `assess_row`, row selectors per scope, `apply_highlight`, `apply_filters` / `row_passes`, `FlatGrouper`, the cycle repo-set rule, and every column's text / colour / tooltip / sort key / filter values.
- Shared fixtures in `tests/hub/conftest.py`, used by every later step: snapshot builder, fake engine delivering scripted snapshots, fake action runner.
- Front-end independence: a minimal fake front end drives `build_engine` through `on_snapshot` and `run_action` only.
- **Scale test** with 10,000 generated rows (10 repos × 1,000 open issues, view mode All): publish (selectors → `assess_row` → highlight → filter → grouper) in `hub.core`, and the model update for a follow-up snapshot with a few changed rows in `hub_ui_integration`. Target: each under 200 ms on the dev machine; H1's analysis confirms or adjusts the number before it becomes the assertion.
- `hub_ui_integration`: `QAbstractItemModelTester` over scripted snapshot sequences (rows added, removed, regrouped, dimmed) — verify first that PySide6 exposes it in `PySide6.QtTest`; a snapshot emitted on a worker thread arrives on the UI thread (`qtbot.waitSignal`); smoke tests (window opens, a snapshot renders, an action is sent). No screenshot comparisons.

### Proposed plan steps

1. Packaging, the two `ignore_imports` lines, `file_lock` shim export, `mcp-coder hub` with install hint and `--no-launch`, `HubOptions`, thin `execute_hub` (one call to `run_hub`), marker and CI.
2. Core model, settings store with the toggle schema, the extension-point protocols (sources, row selectors, cycles, contributors, grouping, columns, actions, toolbar / menus, repo settings, footer) and empty registries, view modes Active / All with the scope and highlight mechanism, `assess_row`, highlight and filter stages, `FlatGrouper`. Table tests.
3. Engine: scheduler, executors, callback, action futures, cycle repo-set rule, error and rate-limit pause; `build_engine` factory. Tests with fake sources and clock; front-end independence test.
4. `issue_cache` and `sessions` sources, `active` and `all_open` row selectors, `status` / `next_action` contributors, column specs, refresh actions, footer segments.
5. UI: window, one-level tree model with incremental updates, column role mapping, view mode list, inline-button delegate, toolbar, menus, docks / UI extensions, context menu and inline button, persistence, repo settings dialog shell; shared fixtures, model tester, thread test, smoke tests, 10,000-row scale test.
6. Log file, single instance, Open config / Run verify, docs (`docs/cli-reference.md`, `docs/coordinator-vscodeclaude.md`).

## Requirements covered

- R-01, R-02, R-03 — active issues of shown repos; Show bot / human / unassigned.
- R-04 — filters hide rows; only the view mode greys. R-05 — view mode list with Active and All, scope / highlight mechanism (F5 adds the two group modes).
- R-10 (Issue, Title, Repo, Status, Next Action), R-11 — status number, name, colour, description tooltip.
- R-14 — sort, filters, visible columns (header right-click column chooser; `ColumnSpec.default_visible`), widths, geometry remembered. R-15 — why-tooltip. R-16 — last fetch per repo.
- R-50 — context menu from the action registry (each action comes with its step). R-60 — toggle schema and the Show-off-pauses rule (entries registered by F1 / F4).
- R-66 — Open config, Run verify. R-70, R-73 — shared cache, regular poll, incremental and full refresh. R-80 — log file.
- N-01, N-03, N-04, N-05, N-06 — engine, extra, single instance (N-03 contracts from {{G0}}).

## Out of scope

Launching and the dialog's toggle entries (F1), Jenkins (F2), PR column and attention colours (F3), bot dispatch (F4), work-group grouper, Groups scope, `next_to_pick`, view modes Active groups / Next tasks in groups and held markers (F5), log view (F6), Issue / Status double-click actions and quick refresh (F7), column filter UI (F8), rate-limit budget (F14). H1 provides the empty extension points they plug into.

## Acceptance criteria

- [ ] `mcp-coder hub` without PySide6 exits 1 with the install hint; with `mcp-coder[hub]` it opens the window.
- [ ] The core types (`IssueKey`, `Fact`, `PartKey` / `CellKey`, `RowFacts`, `AssessContext`, `RowMemory`, `RowView`, `GroupNode`, `HubSnapshot`) match [data-model.md](../data-model.md) field for field; any deviation is changed in data-model.md in the same PR. No `Mapping[str, Any]` payloads in `hub.core` signatures.
- [ ] An unreadable sessions file greys the session cells; no row turns into "Create and start" because of it.
- [ ] `execute_hub` contains no wiring: it builds `HubOptions` from `args` and makes one call, `run_hub(options)` (unit test with `run_hub` patched). Engine, sources, cycles, settings load, log handler and instance lock are set up in `hub.core` (`build_engine`).
- [ ] `--no-launch` sets `HubOptions.no_launch`, empties every cycle's repo set, and writes nothing to `hub.json`.
- [ ] A fake cycle registered in a test runs once per interval with exactly the repos the D-28 rule enables; a repo with Show off is not polled.
- [ ] A fake toolbar toggle, menu entry, dock, row selector and action registered in tests appear without any change to `main_window.py`; the inline button shows the applicable `inline` action.
- [ ] `lint-imports` and `tach check` pass with {{G0}}'s contracts plus the two `ignore_imports` lines; no other contract change.
- [ ] Every row `vscodeclaude status` shows appears with the same next action (both from G2's `status_rows`); Folder / Git / VS Code are in the tooltip.
- [ ] Status cells carry the `labels.json` colour and description; filters hide bot / human / unassigned rows (dropped in the core, never greyed).
- [ ] The toolbar lists the view modes Active and All; switching re-publishes without a poll and survives a restart (`hub.json` `view_mode`; unknown id → Active). All shows every open cached issue of the shown repos with no extra GitHub call; context rows get no next action; PR, Jenkins and session sources still cover only Active rows.
- [ ] A fake `ViewMode` registered in a test with each highlight (`colours`, `active`, `next` with a stubbed `next_to_pick`) dims exactly the expected rows; no other code path sets row greying.
- [ ] The tree model applies a snapshot incrementally (inserts, removals, `dataChanged`; no model reset per snapshot); the inline button is painted by a delegate, not a widget per row.
- [ ] Scale test with 10,000 generated rows: publish and the follow-up model update each stay within the budget fixed in the analysis (target under 200 ms).
- [ ] The UI stays responsive while a source hangs or fails; a failing source's cells grey out (`Fact.error`), and a repo whose `last_checked` stops moving greys its rows and shows its age in the footer.
- [ ] Refresh and Full refresh work; last fetch per repo is shown.
- [ ] Sort, filters, column widths and geometry survive a restart (`hub.json`).
- [ ] A second `mcp-coder hub` does not start a second engine.
- [ ] `hub.log` rotates; Open config and Run verify work.
- [ ] `hub.core` has unit tests without a display, including the column render functions and the front-end independence test; shared fixtures exist in `tests/hub/conftest.py`.
- [ ] `hub_ui_integration`: `QAbstractItemModelTester` passes over scripted snapshot sequences; a worker-thread snapshot arrives on the UI thread (`qtbot.waitSignal`); window opens, a snapshot renders, an action is sent.

## Decisions

- Applied: D-03 (columns), D-04 (view modes; filters hide, highlight greys), D-08 (intervals in code), D-10 (extra), D-14 (`hub.json`), D-18 (threads + callback), D-24 (thin CLI), D-26 (flags), D-27 (no `--headless`), D-28 (toggle schema, cycle repo set), D-29 (`file_lock`), D-90 (PySide6, UI-free core), D-94 (reuse), D-97 (extension points).
- To settle in analysis: issue-cache poll default; whether `get_authenticated_username` is cached per process (else pass it in); hub wording for each `SessionAction`; bring-to-front for the second instance; whether `PySide6.QtTest` exposes `QAbstractItemModelTester` (else a small own model checker); the scale-test budget (target 200 ms each for publish and model update with 10,000 rows).

## Dependencies / references

- Read first: docs/hub/data-model.md (types and fields), docs/hub/requirements.md (§6, §7), docs/hub/architecture.md (§2 contracts, §3 core model and extension points, §4 runtime, §5 persistence, §6 logging, §7 packaging, §8 testing).
- Epic {{EPIC}}; depends on {{G0}} (packages, contracts), {{G2}} (orchestration, `collect_status`, `status_rows`, `fetch_missing`), {{MW2}} (`file_lock`); blocks {{F1}}, {{F2}}, {{F3}}, {{F4}}, {{F5}}, {{F6}}, {{F7}}, {{F8}}, {{F14}}.
