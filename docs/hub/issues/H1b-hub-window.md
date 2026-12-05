<!--
title: Hub window: mcp-coder hub (PySide6) over the hub core
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: H1b
depends_on: [H1a, MW2]
blocks: [F6, F8, F10, F11, F12, P1]
-->

**Blocked by** {{H1a}}, {{MW2}} (`file_lock`). Part of epic {{EPIC}} (step H1b).

## Purpose

`vscodeclaude status` is a one-shot table refreshed by a `.bat` loop. After this issue, `mcp-coder hub` opens one PySide6 window over {{H1a}}'s engine: it lists every active issue of all configured repos, refreshes itself without blocking, and says per row what happens next and why. It replaces `vscodeclaude status` for day-to-day use.

H1b renders and sends actions; every decision is {{H1a}}'s. It runs in Wave 2 next to the feature steps, which register Qt-free specs against {{H1a}}; only steps with Qt code of their own wait for it.

## Scope

### Packaging, CLI, contracts

- `pyproject.toml`: extra `hub = ["PySide6>=6.6"]`; `pytest-qt` in `test`; `hub` added to `dev`. Marker `hub_ui_integration` in `[tool.pytest.ini_options] markers`, added to the fast-run exclusion in `.claude/CLAUDE.md` and `.github/workflows/ci.yml` (plus a CI job that runs it with `QT_QPA_PLATFORM=offscreen`). mypy override for `PySide6.*` if stubs are missing.
- `cli/commands/hub.py` → `execute_hub(args)`; parser `add_hub_parser` next to `add_icoder_parser` in `cli/interactive_parsers.py`; entry in `cli/command_catalog.py` and `cli/main.py`. The command imports `mcp_coder.hub.ui` lazily (`# noqa: PLC0415  # optional extra`, as `cli/main.py` does for startup imports); `ImportError` for `PySide6` → exit 1 with `Install with: pip install "mcp-coder[hub]"` (format of `llm/providers/langchain/_product.py`).
- **Thin CLI, implement pattern** (D-24; reference `execute_implement` → `run_implement_workflow`, counter-example `cli/commands/icoder.py`): `execute_hub(args)` builds {{H1a}}'s `HubOptions` and makes one call, `hub.ui.run_hub(options) -> int`, returning its exit code. No engine, source, settings or logging wiring in `cli`.
- **Flags** (D-26): only "this run differs from saved settings". `--no-launch` → `HubOptions.no_launch` (F1 and F4 honour it). The global `--log-level` already exists. Not added: `--repo`, `--settings PATH`, `--headless` (D-27).
- Contracts, packages and `tach.toml` come from {{G0}}. H1b adds only the two `ignore_imports` lines G0 can't (an unmatched ignore fails the contract), in the commit that adds the imports: `mcp_coder.cli.commands.hub -> mcp_coder.hub.ui` in `layered_architecture` (icoder pattern) and `mcp_coder.hub.ui.** -> PySide6` in `pyside6_library_isolation`.
- `mcp_coder/mcp_workspace.py` shim re-exports MW2's `file_lock` (D-29) — whichever of H1b and {{G6}} merges first; the hub never imports `mcp_workspace` directly.

### UI (`hub/ui/`)

- `adapter.py`: `QtSnapshotBridge(QObject)` with `snapshot_ready = Signal(object)`; `on_snapshot` emits it (queued to the UI thread).
- `run_hub(options)`: creates the `QApplication` and window around {{H1a}}'s `build_engine`, connects the bridge, starts the engine, runs the event loop.
- `main_window.py` (owned by H1b; features only register): toolbar with the view mode list from `VIEW_MODES` and the toggles from `TOOLBAR_TOGGLES`; menus from `MENU_ENTRIES`; tree (`QAbstractItemModel`, one level, fed by `HubSnapshot.groups`; a `QSortFilterProxyModel` only sorts within groups — filtering is the core's); column roles mapped from `COLUMNS`; header right-click column chooser (`ColumnSpec.default_visible`); the row context menu listing every applicable `ACTIONS` entry (with `Action.confirm` as a confirmation dialog); the inline action as a button in the Next Action cell, painted by a `QStyledItemDelegate` (click via `editorEvent`), never a widget per row; repo settings dialog from `REPO_SETTINGS` (menu "Repos…"); footer from `SEGMENTS`. Double-click on a cell runs its `ColumnSpec.double_click` action when it applies (F7, F2, F3 set the ids).
- **Rendering of core fields**: stale cells greyed; `dimmed` rows greyed (nothing else greys a row); `RowView.attention` → row background tint, three fixed colours, legend in the Next Action header tooltip (levels come from {{H1a}}'s anomaly reasons, F2 and F3).
- **Qt-side registries** `hub/ui/extensions/__init__.py` (`DOCKS`, `UI_EXTENSIONS`): `DockSpec(id, title, order, factory(window, bridge) -> QWidget, default_visible)` (a View menu entry per dock); `UiExtension(id, install(window, bridge, app))` for window-level add-ons. H1b registers none (F6 log dock, F8 filter header, F11 tray).
- **Incremental model updates**: a new snapshot is diffed against the model by `GroupKey` / `IssueKey` → `beginInsertRows` / `beginRemoveRows` for added / removed nodes, `dataChanged` for changed rows; no `beginResetModel` per snapshot (selection, scroll and expansion survive).
- Sort column / order, visible columns and column widths (key `table`) and geometry (key `window`) saved to `hub.json` on change / close; the view mode through {{H1a}}'s `set_view_mode` (key `view_mode`).

### Logging, instance, config, verify

- Log file `<app data>/logs/hub.log`: `RotatingFileHandler` (5 MB × 3), registered in {{H1a}}'s `LOG_HANDLERS`; upstream `setup_logging` only writes a plain `FileHandler`.
- Single instance (N-05): `hub/core/instance.py` holds `<app data>/hub.lock` through MW2's `file_lock` (non-blocking; released when the process dies, D-29), taken by `build_engine` only when called with `single_instance=True` (opt-in, default off; `run_hub` passes `True`, {{H1a}}'s probe and the tests don't); a second start exits 1 with "hub already running". Bringing the first window forward (`QLocalServer`) only if cheap.
- **Open config** (action `open_config`, menu entry): opens `get_config_file_path()` with the OS default app; {{H1a}} rebuilds the repo registry on mtime change. **Run verify** (action `run_verify`): `[sys.executable, "-m", "mcp_coder", "verify"]` through `utils.subprocess_runner.execute_command` on a worker; output in a read-only dialog (the hub may not import `cli`).

### Testing (architecture §8)

- UI fixtures in `tests/hub/conftest.py` next to {{H1a}}'s core fixtures: a window over the fake engine and fake action runner, used by every later step's `hub_ui_integration` test.
- `hub_ui_integration`: `QAbstractItemModelTester` over scripted snapshot sequences (rows added, removed, regrouped, dimmed) — verify first that PySide6 exposes it in `PySide6.QtTest`; a snapshot emitted on a worker thread arrives on the UI thread (`qtbot.waitSignal`); smoke tests (window opens, a snapshot renders, an action is sent).
- **Scale test** with 10,000 generated rows (10 repos × 1,000 open issues, view mode All): {{H1a}}'s publish (selectors → `assess_row` → highlight → filter → grouper) and the model update for a follow-up snapshot with a few changed rows. Target: each under 200 ms on the dev machine; the analysis confirms or adjusts the number before it becomes the assertion.
- `execute_hub` unit test with `run_hub` patched.

### Proposed plan steps

1. Packaging, the two `ignore_imports` lines, `file_lock` shim export, `mcp-coder hub` with install hint and `--no-launch`, thin `execute_hub`, marker and CI.
2. Window, one-level tree model with incremental updates, column role mapping, attention tint, view mode list, inline-button delegate, toolbar, menus, docks / UI extensions, context menu, persistence, repo settings dialog; UI fixtures, model tester, thread test, smoke tests, scale test.
3. Log file, single instance, Open config / Run verify, docs (`docs/cli-reference.md`, `docs/coordinator-vscodeclaude.md`).

## Requirements covered

- R-10 (columns), R-14 — sort, filters, visible columns, widths, geometry remembered. R-16 — last fetch shown.
- R-50 — context menu from the action registry (each action comes with its step). R-51 — double-click dispatch.
- R-66 — Open config, Run verify. R-80 — log file.
- N-01 (UI thread never waits), N-04, N-05, N-06 (window side).

## Out of scope

Every decision and the Qt-free extension points ({{H1a}}); feature columns, actions, docks and toggles (F1–F14).

## Acceptance criteria

- [ ] `mcp-coder hub` without PySide6 exits 1 with the install hint; with `mcp-coder[hub]` it opens the window.
- [ ] `execute_hub` contains no wiring: it builds `HubOptions` from `args` and makes one call, `run_hub(options)`; `--no-launch` sets `HubOptions.no_launch` and writes nothing to `hub.json`.
- [ ] `lint-imports` and `tach check` pass with {{G0}}'s contracts plus the two `ignore_imports` lines; no other contract change.
- [ ] The window shows the rows of {{H1a}}'s probe for the same data; Status cells carry the `labels.json` colour and description; Folder / Git / VS Code are in the Next Action tooltip.
- [ ] A fake toolbar toggle, menu entry, dock, UI extension, repo setting and action registered in tests appear without any change to `main_window.py`; the inline button shows the applicable `inline` action.
- [ ] The toolbar lists the registered view modes; the choice survives a restart.
- [ ] The tree model applies a snapshot incrementally (no model reset per snapshot); the inline button is painted by a delegate.
- [ ] Scale test with 10,000 generated rows: publish and the follow-up model update each stay within the budget fixed in the analysis (target under 200 ms).
- [ ] The UI stays responsive while a source hangs or fails; failing cells and stale repos grey, the footer shows the repo's fetch age.
- [ ] Sort, filters, visible columns, widths and geometry survive a restart (`hub.json`).
- [ ] A second `mcp-coder hub` does not start a second engine.
- [ ] `hub.log` rotates; Open config and Run verify work.
- [ ] `hub_ui_integration`: `QAbstractItemModelTester` passes over scripted snapshot sequences; a worker-thread snapshot arrives on the UI thread; window opens, a snapshot renders, an action is sent.

## Decisions

- Applied: D-10 (extra), D-14 (`hub.json`), D-24 (thin CLI), D-26 (flags), D-27 (no `--headless`), D-29 (`file_lock`), D-90 (PySide6), D-97 (H1b owns the main window).
- To settle in analysis: bring-to-front for the second instance; whether `PySide6.QtTest` exposes `QAbstractItemModelTester` (else a small own model checker); the scale-test budget.

## Dependencies / references

- Read first: docs/hub/architecture.md (§2 contracts, §3 extension points, §4 threads, §5 persistence, §6 logging, §7 packaging, §8 testing), docs/hub/data-model.md (§4.10, §4.11).
- Epic {{EPIC}}; depends on {{H1a}} (core, registries, `build_engine`), {{MW2}} (`file_lock`); blocks {{F6}}, {{F8}}, {{F10}}, {{F11}}, {{F12}}, {{P1}}.
