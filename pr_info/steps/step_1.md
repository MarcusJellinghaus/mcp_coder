# Step 1 — Theme setting, `apply_theme` seam, apply at start

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. Write the tests first, then the code. Run mypy, ruff and the tests of the changed modules (unit filter for `tests/hub/core/test_settings.py`; `markers=["hub_ui_integration"]` for `tests/hub/ui/test_theme.py` and `tests/hub/ui/test_app.py`). Format, then make exactly one commit.

## Precondition

#1721 must be in this branch: `src/mcp_coder/hub/core/ui_registry.py` contains `show_favourites`. If it does not, write one line to `pr_info/.blocked.txt` (e.g. `#1721 (show_favourites) not merged into this branch`) and stop.

## WHERE

- `src/mcp_coder/hub/core/settings.py`
- `src/mcp_coder/hub/ui/theme.py` (new)
- `src/mcp_coder/hub/ui/app.py`
- `docs/hub/data-model.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/architecture.md`
- Tests: `tests/hub/core/test_settings.py`, `tests/hub/ui/test_theme.py` (new), `tests/hub/ui/test_app.py`

## WHAT

`pyproject.toml`: no edit in this step — the pin (`hub = ["PySide6>=6.8"]`, `hub-test = ["PySide6-Essentials>=6.8", "pytest-qt"]`, comment "6.8+: QStyleHints.setColorScheme (theme).") is already in place from planning.

`settings.py`: add `"ui": {"theme": "system"}` to `DEFAULTS`.

`theme.py` (new; module docstring: theme choice, Fusion always, the seam tests spy on):

```python
THEME_KEY = "ui.theme"
DEFAULT_THEME = "system"
THEMES: dict[str, Qt.ColorScheme] = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}
"""Theme name -> colour scheme; insertion order is the menu order."""

def resolve_theme(saved: object) -> str: ...
def apply_theme(app: QApplication, theme: str) -> None: ...
```

`app.py`:

```python
def _warn_invalid_theme(engine: HubEngineLike) -> None: ...
```

## HOW

- `app.py` imports the module (`from . import theme`) and calls `theme.apply_theme(...)` through the module attribute, so tests can monkeypatch it.
- In `run_hub`, inside the inner `try` and before `window = HubMainWindow(...)`:
  `theme.apply_theme(app, theme.resolve_theme(engine.settings.get(theme.THEME_KEY)))`.
- After `_apply_saved_log_level(engine)`: `_warn_invalid_theme(engine)` (after `engine.start()`, so the warning reaches `hub.log` and the log buffer).

## ALGORITHM

```
resolve_theme(saved):
    return saved if isinstance(saved, str) and saved in THEMES else DEFAULT_THEME
apply_theme(app, theme):
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(THEMES[theme])
_warn_invalid_theme(engine):
    saved = engine.settings.get(THEME_KEY)
    if resolve_theme(saved) != saved: logger.warning("Invalid hub theme %r in hub.json, using system", saved)
```

## DATA

- `resolve_theme` → one of `"system"`, `"light"`, `"dark"`.
- `apply_theme` → `None`.

## Tests (write first)

`tests/hub/core/test_settings.py` (unit, no Qt):
- `test_theme_default_and_saved_value_wins`: `Settings({}).get("ui.theme") == "system"`; a saved `"dark"` wins.

`tests/hub/ui/test_theme.py` (new, `hub_ui_integration`):
- `resolve_theme`: `"light"`/`"dark"`/`"system"` returned as is; `None`, `"blue"`, `3` → `"system"`.
- `apply_theme` with a fake app object (records `setStyle` args; `styleHints()` returns a fake recording `setColorScheme`): for each theme, style `"Fusion"` and the matching `Qt.ColorScheme`. No real app is changed.

`tests/hub/ui/test_app.py`:
- Add an autouse fixture that monkeypatches `mcp_coder.hub.ui.theme.apply_theme` with a recorder (so no `run_hub` test changes the shared app's style / scheme); return the call list.
- `run_hub` with saved `ui.theme = "dark"` → recorder got `(app, "dark")` once, before the window exists: take `windows_before = len(_hub_windows())` before `run_hub`, record `len(_hub_windows())` inside the spy and assert it equals `windows_before` (pattern of `test_second_hub_exits_when_lock_is_held`).
- Saved `"blue"` → recorder got `"system"`; exactly one WARNING containing `'blue'` (use `caplog`).

`docs`: add a row to `docs/hub/data-model.md` §4.12 table:
`| ui | {theme: "system" \| "light" \| "dark"} | hub UI (#1732) | system; unknown value → system | — |`
and one row to `docs/hub/data-inventory/hub-memory-and-settings.md` for `hub.json` `ui.theme` (View → Theme, applied at start and on change, invalid → `system` + one warning).

`docs/hub/architecture.md` (~line 193): change "Extra `hub = [\"PySide6\"]` (D-10)." to "Extra `hub = [\"PySide6>=6.8\"]` (D-10; 6.8+ for `QStyleHints.setColorScheme`)." to match `pyproject.toml`.
