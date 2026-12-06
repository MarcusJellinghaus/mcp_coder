# Step 11 — Window chrome: toolbar, view modes, toggles, menus, docks, UI extensions

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_11.md`. Implement step 11
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/ui/extensions/__init__.py` (`DockSpec`, `UiExtension`,
  `DOCKS`, `UI_EXTENSIONS`)
- Modify `src/mcp_coder/hub/ui/main_window.py`
- Create `tests/hub/ui/test_window_chrome.py`

## WHAT

```python
# extensions/__init__.py
@dataclass(frozen=True)
class DockSpec:
    id: str
    title: str
    order: int
    factory: Callable[[HubMainWindow, QtSnapshotBridge], QWidget]
    default_visible: bool = True

@dataclass(frozen=True)
class UiExtension:
    id: str
    install: Callable[[HubMainWindow, QtSnapshotBridge, QApplication, HubEngineLike], None]

DOCKS: list[DockSpec] = []
UI_EXTENSIONS: list[UiExtension] = []

# main_window.py
def _build_toolbar(self) -> None
def _build_menus(self) -> None
def _build_docks(self) -> None
def _install_extensions(self) -> None
def menu(self, title: str) -> QMenu          # get-or-create a menu-bar menu
```

## HOW

- Build order in `__init__`: tree → toolbar → menus → docks → UI extensions (step 12
  then restores the saved state after the extensions).
- `HubMainWindow` type in `extensions/__init__.py` under `TYPE_CHECKING` with
  `from __future__ import annotations` (avoids the runtime cycle).
- Toolbar:
  - View mode `QComboBox`: `sorted(view_modes.VIEW_MODES, key=order)` (module attribute);
    current = `resolve_view_mode(modes, engine.settings.get("view_mode")).id`; on change →
    `engine.set_view_mode(mode.id)` (persisted by the engine, key `view_mode`).
  - Toggles: `sorted(ui_registry.TOOLBAR_TOGGLES, key=order)` → checkable `QAction`
    (label, tooltip), checked = `bool(engine.settings.get(toggle.key))`, `toggled` →
    `ui_registry.apply_toggle(engine, toggle, checked)`; disabled when
    `options.no_launch and locked_by_no_launch(toggle.key)`.
- Menus: `ui_registry.MENU_ENTRIES` sorted by `order`, grouped by `entry.menu` in order of
  first appearance; each `QAction` → `self.run_action(entry.action_id)` (global action,
  no key).
- Docks: `sorted(extensions.DOCKS, key=order)` → `QDockWidget(spec.title)`,
  `setObjectName(f"dock_{spec.id}")` (matched by `restoreState`), widget =
  `spec.factory(self, bridge)`, `addDockWidget(RightDockWidgetArea, dock)`,
  `setVisible(spec.default_visible)`, `menu("View").addAction(dock.toggleViewAction())`.
- UI extensions: `for ext in extensions.UI_EXTENSIONS: ext.install(self, bridge,
  QApplication.instance(), engine)`. Extensions decorate the existing header (style +
  event filter); the window never calls `setHeader` and offers no API for it.

## ALGORITHM

```
for toggle in sorted(TOOLBAR_TOGGLES, key=order):
    act = QAction(toggle.label, checkable=True, checked=bool(settings.get(toggle.key)))
    act.setEnabled(not (options.no_launch and locked_by_no_launch(toggle.key)))
    act.toggled.connect(partial(apply_toggle, engine, toggle))
```

## DATA

- Registries are plain lists / dicts read at window build time.

## Tests (write first, `hub_ui_integration`)

One registry test: monkeypatch `TOOLBAR_TOGGLES` (+ a fake `probe.enabled` toggle and a
`launch.interactive` toggle), `MENU_ENTRIES` (+ fake entry in menu "Tools" with a fake
global action in `actions.ACTIONS`), `VIEW_MODES` (+ fake mode), `DOCKS` (+ fake dock),
`UI_EXTENSIONS` (+ fake extension recording its arguments and calling
`engine.settings.get`), then build one window and assert each appears / ran:
- the toolbar combo lists the view modes in order; selecting one calls
  `engine.set_view_mode` and a new window over the same `hub.json` shows it selected;
- toggling a `filters.*` toggle goes through `engine.set_filters` (`filters_set`), the fake
  toggle writes `probe.enabled`;
- the fake menu entry triggers `run_action("fake")` on the runner;
- the fake dock exists with `objectName == "dock_fake"` and a View menu entry;
- the extension received `(window, bridge, app, engine)`.
- `--no-launch`: window with `HubOptions(no_launch=True)` → the `launch.interactive`
  toggle is disabled, the others enabled; with `HubOptions()` all enabled.
