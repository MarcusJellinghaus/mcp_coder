# Step 2 — View → Theme menu

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly. Write the tests first, then the code. Run mypy, ruff and `tests/hub/ui/test_theme.py` plus `tests/hub/ui/test_main_window.py` with `markers=["hub_ui_integration"]`. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/hub/ui/theme.py`
- `src/mcp_coder/hub/ui/main_window.py` (`_build_view_entries`)
- Tests: `tests/hub/ui/test_theme.py`, `tests/hub/ui/test_main_window.py`

## WHAT

`theme.py`:

```python
def build_theme_menu(menu: QMenu, settings: SettingsStore) -> QActionGroup: ...
def _choose(settings: SettingsStore, theme: str, _checked: bool = False) -> None: ...
```

## HOW

- `main_window._build_view_entries`: first statement, before the existing `view.addSeparator()` + zoom block:
  `theme.build_theme_menu(view.addMenu("Theme"), self._engine.settings)` (`from . import theme`).
  Result in the View menu: … extension entries (Clear all filters) → **Theme ▸** → separator → Zoom in / out / Reset zoom → separator → Reset layout.
- `_choose` calls `apply_theme` as a module global (looked up at call time), so `monkeypatch.setattr(theme, "apply_theme", spy)` intercepts it.
- `SettingsStore` from `..core.settings`; `QActionGroup` from `PySide6.QtGui`; `QApplication`, `QMenu` from `PySide6.QtWidgets`.

## ALGORITHM

```
build_theme_menu(menu, settings):
    group = QActionGroup(menu); group.setExclusive(True)
    current = resolve_theme(settings.get(THEME_KEY))
    for name in THEMES:
        act = menu.addAction(name.capitalize()); act.setCheckable(True); act.setChecked(name == current)
        group.addAction(act); act.triggered.connect(partial(_choose, settings, name))
    return group
_choose(settings, theme):
    settings.update(THEME_KEY, lambda _old: theme, notify=False)
    app = QApplication.instance(); if isinstance(app, QApplication): apply_theme(app, theme)
```

## DATA

- Returns the exclusive `QActionGroup` (parented to the menu) with actions "System", "Light", "Dark", in that order.

## Tests (write first)

Use `hub_window` / `make_hub_window` fixtures; monkeypatch `theme.apply_theme` with a recorder in every test that triggers an action.

`tests/hub/ui/test_main_window.py` (`_build_view_entries`):
- The View menu has a "Theme" submenu placed before "Zoom in".

`tests/hub/ui/test_theme.py` (`build_theme_menu`, `_choose`):
- The Theme submenu's actions are "System", "Light", "Dark", checkable, exclusive.
- Default settings → "System" checked; saved `"dark"` → "Dark" checked; saved `"blue"` → "System" checked.
- Triggering "Dark": recorder got `"dark"`; `engine.settings.get("ui.theme") == "dark"`; "Dark" checked, "System" unchecked; the settings change callback was not called (`notify=False` — e.g. `engine.settings.set_on_change(recorder)` stays empty).
