# Summary — Hub window: `mcp-coder hub` (PySide6) over the hub core (#1571, H1b)

## Goal

`mcp-coder hub` opens one PySide6 window over H1a's engine (`hub.core`). It lists
the rows of `HubSnapshot.groups`, refreshes without blocking the UI thread, renders
every core field (status colour, attention tint, stale / dimmed grey, busy text,
footer) and sends actions back to the engine. Every decision stays in `hub.core`;
`hub.ui` only renders and dispatches.

Read before any step: `docs/hub/architecture.md` (§2–§8), `docs/hub/data-model.md`
(§4.10, §4.11), the issue #1571 text, and this file.

## Architectural / design changes

### New layers and boundaries

```
cli.commands.hub ──(lazy import inside try)──> hub.ui.app.run_hub(options) -> int
        │                                              │
        └── hub.core.options.HubOptions                ├── hub.core.app.build_engine(..., single_instance=True)
                                                       ├── QtSnapshotBridge (adapter.py)  ← engine on_snapshot (worker thread)
                                                       └── HubMainWindow (main_window.py) → engine.run_action / set_filters / set_view_mode
```

- **Thin CLI (D-24).** `execute_hub(args)` builds `HubOptions(no_launch=...)` and makes
  one call, `run_hub(options)`. All wiring (engine, bridge, window, signals, logging,
  lock) lives in `hub/ui/app.py` and `hub/core/app.py`.
- **`hub/ui/__init__.py` stays PySide6-free.** Qt is imported only in submodules
  (`app.py`, `adapter.py`, `tree_model.py`, …). Two import-linter `ignore_imports`
  lines are the only contract change:
  `mcp_coder.cli.commands.hub -> mcp_coder.hub.**` (layered_architecture) and
  `mcp_coder.hub.ui.** -> PySide6` (pyside6_library_isolation).
- **Typed against Protocols, not classes.** `hub.core.ui_registry.ToggleTarget`
  (`settings`, `set_filters`) is the Qt-free Protocol `apply_toggle` takes;
  `hub.ui.base.HubEngineLike` extends it with what the window and extensions call.
  `HubEngine` and the test `FakeEngine` both satisfy it (checked by mypy).

### Runtime design (UI side)

- **Bridge (`adapter.py`).** `QtSnapshotBridge.on_snapshot` (any thread) stores the
  latest snapshot and wakes the UI thread once; the UI thread emits
  `snapshot_ready(snapshot)` with only the newest one (latest-wins, no backlog).
  `invoke` (queued `Signal(object)`) runs a callable on the UI thread; action futures,
  F6 and F11 use it.
- **Tree model (`tree_model.py`).** One-level `QAbstractItemModel` over
  `HubSnapshot.groups`. Snapshots are applied incrementally by key (remove → insert →
  reorder → `dataChanged`), never `beginResetModel`. Sorting is a Python sort per
  level plus `layoutChanged`; snapshot order and sort share one reorder helper. No
  `QSortFilterProxyModel` (filtering is the core's). Cell values are computed on
  demand from `ColumnSpec` functions (no cache).
- **Delegate (`delegate.py`).** Paints the inline button in the Next Action cell
  (applicable `Action.inline` with the lowest `order`); clicks via `editorEvent`.
- **One action path.** Context menu, inline button, double-click, menu entries and the
  repo dialog all call `HubMainWindow.run_action(action_id, key, repo)`. Its single
  done-callback hops to the UI thread via `bridge.invoke`, shows `message` in the
  status bar when `ok=False`, and then always (any `ok`) hands the result to the
  `UI_ACTIONS` handler of that id (if any). Handlers get the window's `run_action`
  as a callable (`RunAction`); the repo dialog passes it to its widget factories, so
  a dialog widget sends a repo action as `run_action(action_id, None, repo)`.
- **Qt-side registries (`hub/ui/extensions/__init__.py`).** `UI_ACTIONS`
  (id → handler(result, key, repo, engine, run_action)), `DOCKS` (`DockSpec`), `UI_EXTENSIONS`
  (`UiExtension.install(window, bridge, app, engine)`). The window reads every
  registry list as a module attribute at build time (tests monkeypatch them).
- **Persistence (`persistence.py`).** Table state as a plain dict keyed by
  `ColumnSpec.id` (`visible`, `width`) plus sort column id / order under `table`;
  `saveGeometry` / `saveState` as base64 under `window`; written with
  `notify=False`. Debounced save on header changes, save on close and (via `run_hub`)
  on `aboutToQuit`. Columns are not movable, so no column order is stored. UI
  extensions are installed before the state is restored.
- **`--no-launch`.** One rule `locked_by_no_launch(key)` (`launch.*`,
  `repos.*.interactive`, `repos.*.bot`) disables toolbar toggles and repo dialog
  toggles. Never persisted.

### Core edits (Qt-free, `hub/core/`)

- `ui_registry.ToggleTarget` Protocol; `apply_toggle(target: ToggleTarget, ...)`.
- `log_handlers.py`: `hub_log_path()` and the `"hub_file"` `RotatingFileHandler`
  spec (5 MB × 3, utf-8, `delay=True`, order 10) registered in `LOG_HANDLERS`.
- `HubEngine.start()` lowers the root logger to `min(current, INFO)`; `stop()`
  restores it. `HubEngine(resources: ExitStack | None = None)`, closed in `stop()`.
- `instance.py`: `default_lock_path()`, `hold_instance_lock(stack, path)` over the
  `mcp_coder.mcp_workspace` shim's `file_lock` (timeout 0).
- `build_engine(..., single_instance=False, lock_path=None)`: lock before the log
  handlers; the stack is closed if building fails.
- `actions/menu.py`: global actions `repos` (payload: repo names, `no_launch`,
  snapshot — the dialog needs hidden repos too), `open_config` (no-op),
  `run_verify` (`python -m mcp_coder verify`, 300 s, output as payload); their
  `MENU_ENTRIES` under menu "Settings".

### Plan decisions (KISS, within the issue's requirements)

- `FakeEngine` is extended in place in `tests/hub/conftest.py`; it moves to
  `tests/hub/fakes.py` only if the file would cross 750 lines.
- `UI_ACTIONS` handlers run for every result, `ok=True` or `ok=False` (F12's Verify
  sets `ok` from the exit code and still needs its output dialog); an `ok=False`
  result additionally shows its `message` in the status bar. `run_verify` returns
  `ok=True` for any exit code (output is the payload) and `ok=False` only for a
  timeout / start failure.
- The repo dialog gets the repo list and `no_launch` from the `repos` action's payload
  (built from `ActionContext.registry` / `.options`), so no new engine property.
- PySide6 skipping: per-module `pytest.importorskip` in each UI test module (the
  smoke test's pattern); no `pytest_ignore_collect` hook. Qt imports in
  `tests/hub/ui/conftest.py` only inside fixture bodies.

## Files created / modified

### Created

| Path | Content |
|---|---|
| `src/mcp_coder/cli/commands/hub.py` | `execute_hub(args)` + install hint |
| `src/mcp_coder/hub/ui/app.py` | `run_hub(options) -> int` |
| `src/mcp_coder/hub/ui/base.py` | Qt-free `HubEngineLike` Protocol, `locked_by_no_launch`, `RunAction`, `UiActionHandler` |
| `src/mcp_coder/hub/ui/adapter.py` | `QtSnapshotBridge` |
| `src/mcp_coder/hub/ui/tree_model.py` | `HubTreeModel`, roles, `inline_action` |
| `src/mcp_coder/hub/ui/delegate.py` | `InlineButtonDelegate` |
| `src/mcp_coder/hub/ui/main_window.py` | `HubMainWindow` |
| `src/mcp_coder/hub/ui/persistence.py` | table / window state save + restore |
| `src/mcp_coder/hub/ui/repo_dialog.py` | repo settings dialog + `WIDGET_KINDS` |
| `src/mcp_coder/hub/ui/desktop.py` | `open_path`, `open_config` handler |
| `src/mcp_coder/hub/ui/text_dialog.py` | read-only text dialog, `show_verify_output` handler |
| `src/mcp_coder/hub/ui/extensions/__init__.py` | `UI_ACTIONS`, `DOCKS`, `UI_EXTENSIONS` |
| `src/mcp_coder/hub/core/instance.py` | single-instance lock |
| `src/mcp_coder/hub/core/actions/menu.py` | `REPOS`, `OPEN_CONFIG`, `RUN_VERIFY` |
| `tests/cli/commands/test_hub.py` | CLI + install hint tests |
| `tests/hub/ui/test_engine_protocol.py` | Protocol conformance (Qt-free) |
| `tests/hub/ui/test_adapter.py`, `test_tree_model.py`, `test_tree_model_roles.py`, `test_delegate.py`, `test_scale.py`, `test_main_window.py`, `test_window_actions.py`, `test_window_chrome.py`, `test_persistence.py`, `test_repo_dialog.py`, `test_app.py`, `test_desktop.py`, `test_text_dialog.py` | `hub_ui_integration` tests |
| `tests/hub/core/test_instance.py`, `tests/hub/core/test_log_file.py`, `tests/hub/core/actions/test_menu.py` | core tests |

### Modified

| Path | Change |
|---|---|
| `src/mcp_coder/cli/main.py` | import + dispatch `hub` |
| `src/mcp_coder/cli/interactive_parsers.py` | `add_hub_parser` (`--no-launch`) |
| `src/mcp_coder/cli/command_catalog.py` | `hub` description + INTERACTIVE DEVELOPMENT slot |
| `src/mcp_coder/hub/core/ui_registry.py` | `ToggleTarget`, `apply_toggle` retype, menu entries |
| `src/mcp_coder/hub/core/log_handlers.py` | `hub_log_path`, `HUB_FILE`, `LOG_HANDLERS` |
| `src/mcp_coder/hub/core/engine.py` | root level lower / restore, `resources` stack |
| `src/mcp_coder/hub/core/app.py` | `single_instance`, `lock_path` |
| `src/mcp_coder/hub/core/actions/__init__.py` | register menu actions |
| `.importlinter` | the two `ignore_imports` lines |
| `pyproject.toml` | drop `"PySide6"` from deptry `DEP002` (+ comment line) |
| `vulture_whitelist.py` | Qt overrides, autouse fixture |
| `docs/cli-reference.md` | Command List row + `hub` section |
| `docs/hub/architecture.md` | §3 proxy wording, §8 fixture location |
| `docs/hub/data-model.md` | `inline_action` unused by H1b |
| `tests/cli/commands/test_help.py` | `hub`, count 27 |
| `tests/hub/conftest.py` | `FakeEngine` additions, `fake_engine` fixture, autouse `hub.log` redirect |
| `tests/hub/test_fixtures.py` | `FakeEngine(settings_path=...)` |
| `tests/hub/ui/conftest.py` | `hub_window` fixture (Qt imports in the body) |
| `tests/hub/core/test_engine_log_handlers.py` | root level restored after `stop()` |
| `tests/hub/core/test_ui_registry.py` | `apply_toggle` with `FakeEngine`, menu entry list |

## Steps (one commit each)

1. `mcp-coder hub` command, minimal `run_hub`, contracts, deptry, CLI docs
2. Hub design doc fixes (architecture §3 / §8, data-model)
3. Engine Protocols and `FakeEngine` extension
4. Snapshot bridge (latest-wins, `invoke`)
5. Tree model: structure, incremental updates, sort, display text
6. Tree model: colours and tooltips
7. Inline-button delegate
8. Scale test (10,000 rows)
9. Main window: tree, column chooser, footer, window API, close hooks, `hub_window` fixture
10. Window action path: context menu, inline, double-click, status bar, `UI_ACTIONS`
11. Window chrome: toolbar, view modes, toggles, menus, docks, UI extensions
12. Persistence (`hub.json` table / window state)
13. Repos… action and repo settings dialog
14. `run_hub` wiring: window, Ctrl+C, `aboutToQuit`
15. `hub.log` and root logger level
16. Single-instance lock
17. `open_path` and Open config
18. Run verify

## Rules for every step

- Checks before the commit: `run_format_code`, pylint, mypy, ruff, the fast pytest run
  (`-n auto`, CLAUDE.md marker exclusions), and for UI steps the explicit
  `markers=["hub_ui_integration"]` run; lint-imports, tach and vulture when imports
  or new public names change. All must pass.
- Every `hub/ui/` module and `main_window.py` stay under 750 lines; split by concern
  (new module) when a module approaches it.
- UI test modules start with `pytestmark = pytest.mark.hub_ui_integration`,
  `pytest.importorskip("pytestqt")` and `pytest.importorskip("PySide6.QtWidgets")`.
- In UI test modules (steps 4–18), import PySide6 and every Qt-using `hub.ui` module
  (`adapter`, `tree_model`, `delegate`, `main_window`, …) inside the test functions or
  fixtures, never at module level after the `importorskip` calls — a module-level
  import below them fails ruff E402. PLC0415 is already ignored for `tests/`.
  Qt-free imports (`hub.core`, `hub.ui.base`, `tests.hub.conftest`) stay at the top.
- `hub/ui` imports only `PySide6.QtCore`, `PySide6.QtGui`, `PySide6.QtWidgets`. If a
  needed class lives elsewhere: write one line to `pr_info/.blocked.txt` and stop.
- If lint-imports or tach need more than the two `ignore_imports` lines: write one line
  to `pr_info/.blocked.txt` and stop.
- Do not edit `pr_info/TASK_TRACKER.md`.
