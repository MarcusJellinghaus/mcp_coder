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

```python
IssueKey = tuple[str, int]                    # (repo_full_name, number)

@dataclass(frozen=True)
class Fact(Generic[T]):                        # one source's knowledge of one issue
    value: T | None
    fetched_at: datetime | None
    error: str | None = None                   # set → UI greys cells reading it (N-01)

@dataclass(frozen=True)
class RowFacts:
    key: IssueKey
    repo_name: str                             # [coordinator.repos.<name>]
    parts: Mapping[str, Fact[Any]]             # keyed by FactSource.name

class Attention(IntEnum): NONE = 0; YELLOW = 1; RED = 2; DARK_RED = 3

@dataclass(frozen=True)
class RowView:                                 # what front-ends render
    key: IssueKey; repo_name: str; title: str; url: str
    status: StatusInfo | None                  # label, short ("01"), name, color, description, category
    kind: Literal["bot", "human", "unassigned", "none"]
    attention: Attention
    next_action: str; why: tuple[str, ...]     # R-15 tooltip lines
    inline_action: str | None                  # action id for the one inline button
    cells: Mapping[str, Any]                   # per-feature values, keyed by contributor name
    stale: frozenset[str]                      # source names whose fact is old or failed
    context: bool                              # selected only for context (F5 epic header, F11 favourite): no next action
    held: bool                                 # set by F5's hold contributor
    highlight: bool                            # e.g. F5's next in epic
    filtered: bool                             # set by the filter stage; the grouper decides how it shows

@dataclass(frozen=True)
class HubSnapshot:
    issues: Mapping[IssueKey, IssueData]       # every cached issue of the shown repos (context facts)
    rows: tuple[RowView, ...]; footer: tuple[FooterItem, ...]
    repos: Mapping[str, RepoState]             # last_fetched, error, paused
    sources: Mapping[str, SourceState]         # last_ok, last_error, next_due, running
    taken_at: datetime
```

### Extension points

| Point | Module | Interface | H1 registers |
|---|---|---|---|
| Fact sources | `hub/core/sources/__init__.py` (`SOURCES`) | `FactSource` protocol: `name`, `cost: Literal["github", "local"]`, `interval: timedelta`, `enabled(settings) -> bool`, `poll(ctx: PollContext) -> SourceResult`. `PollContext` = repos, settings, current snapshot, `full: bool`. `SourceResult` = `facts: dict[IssueKey, Any]`, `issues: dict[IssueKey, IssueData] \| None` (context facts; `issue_cache` only), `global_facts: dict[str, Any]` (footer data), `repo_fetched: dict[str, datetime]`. Sources never change GitHub, Jenkins or sessions; the only files they write are the shared caches they refresh. | `issue_cache`, `sessions` |
| Row selectors | `hub/core/rows/__init__.py` (`ROW_SELECTORS`) | `RowSelector(name, order, select(snapshot_issues, ctx) -> dict[IssueKey, bool])`: which cached issues become rows; the bool marks context-only rows (`RowView.context`). A row picked by any non-context selector is a normal row. | `active` (open past status 01, status 01 assigned to me, every tracked session's issue incl. closed) |
| Cycles | `hub/core/cycles/__init__.py` (`CYCLES`) | `Cycle` protocol: `name`, `interval: timedelta`, `toggle: Literal["interactive", "bot"]`, `run(ctx: CycleContext) -> CycleResult`. `CycleContext` = enabled repos, options, settings, current snapshot, `stop: threading.Event`. The engine computes the enabled repo set by one rule (D-28: global `launch.<toggle>`, no `--no-launch`, `repos.<name>.show` and `repos.<name>.<toggle>`) and calls `run` once per interval with it; it skips the run when the set is empty, never runs a cycle twice at once, and sets `stop` on `stop()` or when the toggle goes off. `CycleResult(log_lines, refresh: tuple[source names], label_writes)`. | none (F1, F4 register) |
| Row assessment | `hub/core/assess/__init__.py` (`CONTRIBUTORS`) | `RowContributor` protocol: `name`, `order: int`, `contribute(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None`. Pure; `assess_row()` applies them by `order`; attention is the max, `why` lines append. `AssessContext` holds label config and settings, built once per snapshot. | `status` (100), `next_action` (300) |
| Columns | `hub/core/columns/__init__.py` (`COLUMNS`) | `ColumnSpec(id, header, order, width, default_visible: bool, text: RowView → str, sort_key, background → hex \| None, tooltip → str \| None, double_click: action id \| None, filter_values: RowView → Iterable[str] \| None)`. Pure functions in `hub.core`, table-tested without a display; `hub.ui` only maps them to Qt roles. | Issue, Title, Repo, Status, Next Action |
| Actions | `hub/core/actions/__init__.py` (`ACTIONS`) | `Action(id, label, order, scope: "row" \| "global", applies(row \| None, snapshot) -> bool, run(ctx, row) -> ActionResult, inline: bool, confirm: str \| None, long_running: bool = False)`. `run` executes on a worker thread; `long_running` actions (e.g. F9's merge, which can wait minutes for CodeQL) run on a separate single-thread executor so they never starve sources; `ActionResult(ok, message, refresh: tuple[source names])`. H1 renders the context menu (every applicable action, registry order) and the inline button (the applicable `inline` action with the lowest `order`) from this list. | `refresh`, `full_refresh`, `open_config`, `run_verify` |
| Toolbar, menus | `hub/core/ui_registry.py` (`TOOLBAR_TOGGLES`, `MENU_ENTRIES`) | `ToolbarToggle(id, label, order, key: hub.json path)` — global checkboxes next to the filters; `MenuEntry(menu, id, label, order, action id)`. Qt-free; H1 renders them. | Show bot / human / unassigned toggles; Refresh, Full refresh, Open config, Run verify, Repos… entries |
| Docks, UI extensions | `hub/ui/extensions/__init__.py` (`DOCKS`, `UI_EXTENSIONS`) | `DockSpec(id, title, order, factory(window, bridge) -> QWidget, default_visible)` (a View menu entry per dock); `UiExtension(id, install(window, bridge, app))` for window-level add-ons. Qt-side. | none (F6 log dock, F11 tray) |
| Grouping | `hub/core/groups.py` (`GROUPER`) | `Grouper` protocol: `group(rows: Sequence[RowView], snapshot) -> list[GroupNode]`; `GroupNode(key, label, row: RowView \| None, children: list[RowView], summary: str \| None)`. One level deep. Sorting applies within each group and among top-level nodes. After any grouper, the engine lifts rows with `cells["pinned"]` (F11's favourites) into a top "Favourites" group. | `FlatGrouper` (every unfiltered row top-level; filtered rows left out); F5 replaces it |
| Repo settings | `hub/core/settings_ui.py` (`REPO_SETTINGS`) | `RepoSetting(id, label, order, kind: "toggle" \| "readonly" \| "link" \| "button", key: hub.json path \| None, value: (repo, settings) -> Any, action id \| None)`. H1 builds the repo settings dialog shell (one row per configured repo) from the list. | none (F1 adds Show / Launch interactive / `auto_merge`, F4 Launch bot, F12 extras) |
| Footer | `hub/core/footer/__init__.py` (`SEGMENTS`) | `FooterSegment(id, order, render(snapshot) -> FooterItem \| None)`; `FooterItem(text, tooltip, attention)`. | `last_fetch`, `engine_state` |
| Poll interval | `hub/core/engine.py` | `IntervalPolicy` protocol: `interval_for(source, snapshot) -> timedelta \| None` (`None` = paused). Default returns `source.interval`. | default policy |
| Settings | `hub/core/settings.py` | `SettingsStore.get(key, default)` / `update(key, fn)`; each feature owns one top-level key of `hub.json`; unknown keys survive a save. Toggle schema (D-28), owned by H1: `repos.<name>` = `{show, interactive, bot}` (show defaults on, the others off), `launch` = `{interactive, bot}` (off). | `filters`, `column_filters`, `table`, `window`, `repos`, `launch` |

A feature registers by adding its module and one entry to the list; `order` fixes position, so parallel steps don't conflict. H1 owns the main window; no feature step edits it.

### Engine (`hub/core/engine.py`)

- `HubEngine(sources, cycles, contributors, grouper, actions, segments, settings, on_snapshot, interval_policy, executor=None, clock=...)`; `start()`, `stop()`, `refresh(source=None, full=False) -> Future`, `run_action(action_id, key=None) -> Future[ActionResult]`, `set_filters(filters, column_filters)` (saved to `hub.json`), `snapshot` property.
- One scheduler thread submits due sources and cycles to a `ThreadPoolExecutor` (≈4 workers); neither runs twice at once; `long_running` actions use a separate single-thread executor. Each result is merged under a lock; then row selectors → `assess_row` → filter stage → grouper, and the new `HubSnapshot` goes to `on_snapshot` (D-18). Filter changes (`set_filters`) re-run the last three without a poll. Failures set `Fact.error` / `SourceState.last_error`; old facts stay.
- `GitHubRateLimitError` (via `workflow_utils.rate_limit.as_rate_limit`) from a `github` source pauses all `github` sources until `reset_at` (5 min if unknown) and logs `log_rate_limit_stop` once.
- **Wiring lives in `hub.core`** (D-24): a factory `build_engine(options: HubOptions, on_snapshot, *, settings_path=None) -> HubEngine` (e.g. `hub/core/app.py`) takes the single-instance lock, adds the hub log handler, loads `hub.json`, and builds the engine from the registries. `options` reaches cycles through `CycleContext.options`, so F1 / F4 can honour `no_launch`. A Textual front end reuses the factory. `hub.ui.run_hub(options) -> int` only creates the `QApplication` and window around it, connects the Qt bridge, starts the engine and runs the event loop.

### Sources and assessment

- **`issue_cache`** (GitHub, default 3 min, D-08): per shown repo (`repos.<name>.show`; Show off = paused, D-28), G2's moved cache builder (today `_build_cached_issues_by_repo` in `cli/commands/coordinator/commands_vscodeclaude.py`) with session issue numbers as `additional_issues`; `full=True` → `force_refresh=True`; last fetch from `get_issue_cache_last_checked`. One failing repo marks only its rows stale. Returns every cached issue as context facts (`SourceResult.issues`). Also runs the launch preview per repo: `build_eligible_issues_with_branch_check` and `find_untrusted_launch_keys` (`workflows/vscodeclaude/issues.py`).
- **`active` row selector**: open issues past status 01, status-01 issues assigned to me (`get_authenticated_username`), and every tracked session's issue (closed ones included, so cleanup stays visible).
- **`sessions`** (local, 10 s): `load_sessions()` + `build_assessments(sessions, cached_issues_by_repo, fetch_missing=False)` (G2) from the current snapshot's issue facts, which include every session issue; a missing one gives unknown facts, never a GitHub call. Read-only: never `apply_assessments`.
- **`status` contributor**: `StatusInfo` from `labels.json` via `load_labels_config(get_labels_config_path())` (colour, description, category); `kind` from category (`bot_pickup` / `bot_busy` → bot, `human_action` → human; no assignee past 01 → unassigned).
- **`next_action` contributor**: session rows from `SessionAssessment.decision` (hub wording table next to `ACTION_DISPLAY` in `vscodeclaude/status.py`; `SKIP` shows its reason); no-session rows as `display_status_table` does (Create and start / Needs branch / untrusted: review-only / awaiting merge); bot rows "bot: waiting" / "bot: running". `why` = `SessionAssessment.to_explain()` lines plus Folder, Git and VS Code state (D-03).
- **Filter stage** `hub/core/filters.py` (pure): `mark_filtered(rows, filters, column_filters, columns)` sets `RowView.filtered` from Show bot / human / unassigned and from `row_passes(row, column_filters, columns)` (excluded values per column, `hub.json` `column_filters`, via `ColumnSpec.filter_values`; F8 adds the UI that edits them). Rows are never dropped here; the grouper decides (D-04).

### UI (`hub/ui/`)

- `adapter.py`: `QtSnapshotBridge(QObject)` with `snapshot_ready = Signal(object)`; `on_snapshot` emits it (queued to the UI thread).
- `main_window.py` (owned by H1; features only register): toolbar from `TOOLBAR_TOGGLES` (filter checkboxes; F1 / F4 add the global Launch toggles); menus from `MENU_ENTRIES`; tree (`QAbstractItemModel`, one level, fed by `GROUPER`; a `QSortFilterProxyModel` only sorts within groups — filtering is the core's); column roles mapped from `COLUMNS`; the row context menu listing every applicable `ACTIONS` entry; the inline action as a button in the Next Action cell; docks from `DOCKS` (View menu) and `UI_EXTENSIONS`; repo settings dialog from `REPO_SETTINGS` (menu "Repos…"); footer from `SEGMENTS`. Stale cells are greyed; `context` and `filtered` rows that the grouper keeps are greyed, `highlight` rows emphasised. Double-click on a cell runs its `ColumnSpec.double_click` action through the registry when it applies (F7, F2, F3 set the ids).
- Sort column/order, column widths and geometry saved to `hub.json` on change / close.

### Settings, logging, instance

- `hub.json` = `get_user_app_data_dir("mcp_coder") / "hub.json"` (`utils/user_app_data` shim), atomic write. Toggle schema as above; `repos.<name>.show` defaults to on (toggle entry registered by F1).
- Log file `<app data>/logs/hub.log`: `RotatingFileHandler` (5 MB × 3) added by `build_engine` (`hub.core`), not by `execute_hub`; upstream `setup_logging` only writes a plain `FileHandler`.
- Single instance (N-05): `hub/core/instance.py` holds `<app data>/hub.lock` through MW2's `file_lock` (non-blocking; released when the process dies, D-29); a second start exits 1 with "hub already running". Bringing the first window forward (`QLocalServer`) only if cheap.
- **Open config**: opens `get_config_file_path()` with the OS default app. **Run verify**: `[sys.executable, "-m", "mcp_coder", "verify"]` through `utils.subprocess_runner.execute_command` on a worker; output shown in a read-only dialog (the hub may not import `cli`).

### Testing (architecture §8)

- `hub.core`: table tests for `assess_row`, row selectors, `mark_filtered` / `row_passes`, `FlatGrouper`, the cycle repo-set rule, and every column's text / colour / tooltip / sort key / filter values.
- Shared fixtures in `tests/hub/conftest.py`, used by every later step: snapshot builder, fake engine delivering scripted snapshots, fake action runner.
- Front-end independence: a minimal fake front end drives `build_engine` through `on_snapshot` and `run_action` only.
- `hub_ui_integration`: `QAbstractItemModelTester` over scripted snapshot sequences (rows added, removed, regrouped, filtered) — verify first that PySide6 exposes it in `PySide6.QtTest`; a snapshot emitted on a worker thread arrives on the UI thread (`qtbot.waitSignal`); smoke tests (window opens, a snapshot renders, an action is sent). No screenshot comparisons.

### Proposed plan steps

1. Packaging, the two `ignore_imports` lines, `file_lock` shim export, `mcp-coder hub` with install hint and `--no-launch`, `HubOptions`, thin `execute_hub` (one call to `run_hub`), marker and CI.
2. Core model, settings store with the toggle schema, the extension-point protocols (sources, row selectors, cycles, contributors, grouping, columns, actions, toolbar / menus, repo settings, footer) and empty registries, `assess_row`, filter stage, `FlatGrouper`. Table tests.
3. Engine: scheduler, executors, callback, action futures, cycle repo-set rule, error and rate-limit pause; `build_engine` factory. Tests with fake sources and clock; front-end independence test.
4. `issue_cache` and `sessions` sources, `active` row selector, `status` / `next_action` contributors, column specs, refresh actions, footer segments.
5. UI: window, one-level tree model, column role mapping, toolbar, menus, docks / UI extensions, context menu and inline button, persistence, repo settings dialog shell; shared fixtures, model tester, thread test, smoke tests.
6. Log file, single instance, Open config / Run verify, docs (`docs/cli-reference.md`, `docs/coordinator-vscodeclaude.md`).

## Requirements covered

- R-01, R-02, R-03 — active issues of shown repos; Show bot / human / unassigned.
- R-10 (Issue, Title, Repo, Status, Next Action), R-11 — status number, name, colour, description tooltip.
- R-14 — sort, filters, visible columns (header right-click column chooser; `ColumnSpec.default_visible`), widths, geometry remembered. R-15 — why-tooltip. R-16 — last fetch per repo.
- R-50 — context menu from the action registry (each action comes with its step). R-60 — toggle schema and the Show-off-pauses rule (entries registered by F1 / F4).
- R-66 — Open config, Run verify. R-70, R-73 — shared cache, regular poll, incremental and full refresh. R-80 — log file.
- N-01, N-03, N-04, N-05, N-06 — engine, extra, single instance (N-03 contracts from {{G0}}).

## Out of scope

Launching and the dialog's toggle entries (F1), Jenkins (F2), PR column and attention colours (F3), bot dispatch (F4), work-group grouper, context rows and held markers (F5), log view (F6), Issue / Status double-click actions and quick refresh (F7), column filter UI (F8), rate-limit budget (F14). H1 provides the empty extension points they plug into.

## Acceptance criteria

- [ ] `mcp-coder hub` without PySide6 exits 1 with the install hint; with `mcp-coder[hub]` it opens the window.
- [ ] `execute_hub` contains no wiring: it builds `HubOptions` from `args` and makes one call, `run_hub(options)` (unit test with `run_hub` patched). Engine, sources, cycles, settings load, log handler and instance lock are set up in `hub.core` (`build_engine`).
- [ ] `--no-launch` sets `HubOptions.no_launch`, empties every cycle's repo set, and writes nothing to `hub.json`.
- [ ] A fake cycle registered in a test runs once per interval with exactly the repos the D-28 rule enables; a repo with Show off is not polled.
- [ ] A fake toolbar toggle, menu entry, dock, row selector and action registered in tests appear without any change to `main_window.py`; the inline button shows the applicable `inline` action.
- [ ] `lint-imports` and `tach check` pass with {{G0}}'s contracts plus the two `ignore_imports` lines; no other contract change.
- [ ] Every row `vscodeclaude status` shows appears with the same next action; Folder / Git / VS Code are in the tooltip.
- [ ] Status cells carry the `labels.json` colour and description; filters hide bot / human / unassigned rows.
- [ ] The UI stays responsive while a source hangs or fails; the failing repo's rows grey out, the footer names the error.
- [ ] Refresh and Full refresh work; last fetch per repo is shown.
- [ ] Sort, filters, column widths and geometry survive a restart (`hub.json`).
- [ ] A second `mcp-coder hub` does not start a second engine.
- [ ] `hub.log` rotates; Open config and Run verify work.
- [ ] `hub.core` has unit tests without a display, including the column render functions and the front-end independence test; shared fixtures exist in `tests/hub/conftest.py`.
- [ ] `hub_ui_integration`: `QAbstractItemModelTester` passes over scripted snapshot sequences; a worker-thread snapshot arrives on the UI thread (`qtbot.waitSignal`); window opens, a snapshot renders, an action is sent.

## Decisions

- Applied: D-03 (columns), D-08 (intervals in code), D-10 (extra), D-14 (`hub.json`), D-18 (threads + callback), D-24 (thin CLI), D-26 (flags), D-27 (no `--headless`), D-28 (toggle schema, cycle repo set), D-29 (`file_lock`), D-90 (PySide6, UI-free core), D-94 (reuse), D-97 (extension points).
- To settle in analysis: issue-cache poll default; whether `get_authenticated_username` is cached per process (else pass it in); hub wording for each `SessionAction`; bring-to-front for the second instance; whether `PySide6.QtTest` exposes `QAbstractItemModelTester` (else a small own model checker).

## Dependencies / references

- Read first: docs/hub/requirements.md (§6, §7), docs/hub/architecture.md (§2 contracts, §3 core model and extension points, §4 runtime, §5 persistence, §6 logging, §7 packaging, §8 testing).
- Epic {{EPIC}}; depends on {{G0}} (packages, contracts), {{G2}} (orchestration, `fetch_missing`), {{MW2}} (`file_lock`); blocks {{F1}}, {{F2}}, {{F3}}, {{F4}}, {{F5}}, {{F6}}, {{F7}}, {{F8}}, {{F14}}.
