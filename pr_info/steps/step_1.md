# Step 1 — Toolbar toggles as raised push buttons

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only** (`pr_info/steps/step_1.md`).
> Write the tests first, then the implementation. Run format, mypy, ruff and the listed tests;
> all must pass. Produce exactly one commit for this step. Do not touch the refresh menu
> entries / actions — that is step 2.

## Precondition

`src/mcp_coder/hub/core/ui_registry.py` defines `ToolbarToggle(id, label, order, key, tooltip)`
and `src/mcp_coder/hub/ui/chrome.py` defines `apply_chrome(window, toolbar)`. If not, write one
line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/ui/window_chrome.py`
- `src/mcp_coder/hub/ui/main_window.py` (type of `toggle_actions` only)
- `src/mcp_coder/hub/ui/chrome.py`
- `docs/hub/architecture.md` (row "Toolbar toggles, menu entries")
- Tests: `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_window_chrome.py`,
  `tests/hub/ui/test_launch_bot_ui.py`, `tests/hub/ui/test_chrome.py`,
  `tests/hub/ui/test_main_window.py`

## WHAT

### `hub/core/ui_registry.py`

```python
ToggleKind = Literal["filter", "switch"]

@dataclass(frozen=True)
class ToolbarToggle:
    id: str
    label: str
    order: int
    key: str
    tooltip: str | None = None
    kind: ToggleKind = "filter"
    group: str | None = None

def toggle_text(toggle: ToolbarToggle, checked: bool, no_launch: bool) -> str: ...
```

`TOOLBAR_TOGGLES` (orders and keys unchanged):

| id | label | kind | group |
|----|-------|------|-------|
| show_bot | `Bot` | filter | `Show` |
| show_human | `Human` | filter | `Show` |
| show_unassigned | `Unassigned` | filter | `Show` |
| show_favourites | `Favourites` | filter | `Show` |
| launch_interactive | `Launch interactive` | switch | `Automation` |
| launch_bot | `Launch bot` | switch | `Automation` |

Keep the automation labels: `launch_tooltip` builds `<label>: a, b` from them.

### `hub/ui/chrome.py`

```python
SWITCH_COLOURS = ("#2e7d32", "#ffffff")       # (fill, text) in light
DARK_SWITCH_COLOURS = ("#4caf50", "#000000")  # (fill, text) in dark

def toggle_colours(palette: QPalette) -> tuple[QColor, QColor, QColor, QColor]:
    """Return (checked fill, checked text, switch fill, switch text)."""
```

`apply_chrome` appends to the toolbar stylesheet it already sets (still its only
`setStyleSheet` on the toolbar):

```
QToolBar QPushButton:checked { background-color: <fill>; color: <text>; }
QToolBar QPushButton[kind="switch"]:checked { background-color: <switch fill>; color: <switch text>; }
```

### `hub/ui/window_chrome.py`

- `toggle_actions: dict[str, QPushButton]` (same in `main_window.py`, where it is initialised).
- `_build_toolbar` renders each toggle as a `QPushButton`.
- New module function `_set_toggle_text(button, toggle, checked) -> None`.

## HOW

- `toggle_text` is pure and Qt-free; `hub.core` must not import Qt (import-linter).
- The button's `kind` dynamic property is set **before** `toolbar.addWidget` (property selectors
  are evaluated at polish time; `apply_chrome` runs after `_build_toolbar`).
- `addWidget` returns a `QWidgetAction` that stays enabled → enable / disable the **button**.
- `QPushButton` takes focus by default → `setFocusPolicy(Qt.FocusPolicy.NoFocus)`.
- Set checked state, text and enabled **before** connecting `toggled`, so `--no-launch` writes
  nothing to `hub.json`.
- `update_launch_tooltips` keeps working unchanged (`toolTip` / `setToolTip` exist on
  `QPushButton`).
- Theme switch: #1732's `changeEvent → _apply_palette → apply_chrome` re-applies the rules; no
  new hook.

## ALGORITHM

`toggle_text`:
```
if toggle.kind == "filter": return toggle.label
if no_launch: return f"{toggle.label}: OFF (--no-launch)"
return f"{toggle.label}: {'ON' if checked else 'OFF'}"
```

`_build_toolbar` (after the view-mode combo):
```
groups: dict[str | None, list[ToolbarToggle]] = {}   # insertion order = first appearance
for toggle in sorted(TOOLBAR_TOGGLES, key=order): groups.setdefault(toggle.group, []).append(toggle)
for group, members in groups.items():
  toolbar.addSeparator(); if group: toolbar.addWidget(QLabel(f"{group}:"))
  for toggle in members:   # order kept within the group
    locked = options.no_launch and locked_by_no_launch(toggle.key)
    checked = False if locked else _toggle_checked(engine, toggle)
    button = QPushButton(); setCheckable(True); setChecked(checked); setFocusPolicy(NoFocus); setProperty("kind", toggle.kind)
    button.setText(toggle_text(toggle, checked, locked)); tooltip if any; setEnabled(not locked)
    toggled → partial(_set_toggle_text, button, toggle); toggled → partial(apply_toggle, engine, toggle)
    toolbar.addWidget(button); toggle_actions[toggle.id] = button
```

## DATA

- `toggle_text` → `str`, e.g. `"Bot"`, `"Launch bot: ON"`, `"Launch bot: OFF"`,
  `"Launch bot: OFF (--no-launch)"`.
- `toggle_colours` → 4 `QColor`s; light / dark switch colours picked by `theme.is_dark(palette)`;
  checked fill / text = palette `Highlight` / `HighlightedText`.

## Tests (write first)

`tests/hub/core/test_ui_registry.py` (unit):
- `test_toolbar_toggles_registered`: tuples now include `label`, `kind`, `group` per the table.
- Parametrised `test_toggle_text`: filter checked / unchecked → label; switch on → `: ON`, off →
  `: OFF`; switch with `no_launch=True` (checked or not) → `: OFF (--no-launch)`.
- `test_toggle_with_and_without_tooltip`: also assert defaults `kind == "filter"`,
  `group is None`.

`tests/hub/ui/test_window_chrome.py` (`hub_ui_integration`):
- Every `toggle_actions` value is a `QPushButton`, checkable, `focusPolicy() == NoFocus`,
  `isFlat()` is `False`.
- Group labels: the toolbar's `QLabel` texts include `Show:` and `Automation:`, in that order,
  each preceded by a separator action.
- Texts: `show_bot` reads `Bot`; `launch_bot` reads `Launch bot: OFF`; after
  `setChecked(True)` it reads `Launch bot: ON` and `hub.json` holds `launch.bot = true`.
- `button.property("kind")` is `"switch"` for the launch toggles, `"filter"` for the others.
- Existing tests keep passing (`_patch_registries`' `PROBE` / `LAUNCH` use the defaults).

`tests/hub/ui/test_launch_bot_ui.py`:
- `test_no_launch_disables_the_toolbar_toggle`: additionally assert `not toggle.isChecked()` and
  `toggle.text() == "Launch bot: OFF (--no-launch)"`; stored `launch.bot` stays `True`.

`tests/hub/ui/test_chrome.py`:
- Parametrised light (`#f0f0f0`) / dark (`#2d2d2d`) palettes: `toggle_colours` returns the
  palette `Highlight` / `HighlightedText` and the light / dark switch colours.
- After `apply_chrome`, the toolbar stylesheet contains
  `QPushButton:checked { background-color: <Highlight>` and
  `QPushButton[kind="switch"]:checked { background-color: <green>`; `hub_window.styleSheet()`
  stays `""`.

`tests/hub/ui/test_main_window.py`:
- Modelled on `test_palette_change_reapplies_the_chrome`: after `setPalette(_dark_palette())`
  the toolbar stylesheet eventually contains `DARK_SWITCH_COLOURS[0]`.

## Docs

`docs/hub/architecture.md`, row "Toolbar toggles, menu entries": mention `ToolbarToggle.kind`
(`filter` / `switch`) and `group`, rendered as checkable push buttons in labelled groups.

## Checks

- `mcp__mcp-tools-py__run_format_code`
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`
- Unit: `tests/hub/core/test_ui_registry.py` with the unit filter.
- Qt: `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_launch_bot_ui.py`,
  `tests/hub/ui/test_chrome.py`, `tests/hub/ui/test_main_window.py`,
  `tests/hub/ui/test_persistence.py` with `markers=["hub_ui_integration"]`.

## Commit

`feat(hub): toolbar toggles as raised push buttons in labelled groups`
