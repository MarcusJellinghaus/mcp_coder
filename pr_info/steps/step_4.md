# Step 4 — Group switch moves to View → Pinned & starred group

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`)
only. Write the tests first, then the change. Reuse `ToolbarToggle`,
`_toggle_checked` and `ui_registry.apply_toggle`; do not add a checkable
form to `MenuEntry`. One commit.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py` — remove the `show_favourites` entry from `TOOLBAR_TOGGLES`
- `src/mcp_coder/hub/ui/window_chrome.py` — toggle constant, View action, slot
- `src/mcp_coder/hub/ui/main_window.py` — call the builder after `self._build_prs_menu()`
- Docstrings: `src/mcp_coder/hub/ui/favourites.py` (group disappears when switched off), `src/mcp_coder/hub/core/publish.py` module docstring ("skipped with the Pinned & starred group off")
- Tests: `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_window_chrome.py`

## WHAT

`window_chrome.py`:

```python
PINNED_GROUP_TOGGLE = ui_registry.ToolbarToggle(
    "show_favourites", "Pinned & starred group", 0, "filters.show_favourites"
)
"""View-menu switch of the Pinned & starred group; not in ``TOOLBAR_TOGGLES``."""
_PINNED_GROUP_TEXT = "Pinned && starred group"   # "&&": a single "&" is a mnemonic

class WindowChrome(WindowActions):
    pinned_group_action: QAction

    def _build_pinned_group_action(self) -> None:
        """Add the checkable View → Pinned & starred group."""

    def _on_pinned_group_toggled(self, checked: bool) -> None:
        """Slot of ``toggled``: save the switch through the engine's filters."""
```

Add `"PINNED_GROUP_TOGGLE"` to `__all__`.

## HOW

- `main_window.py`: `self._build_pinned_group_action()` right after `self._build_prs_menu()`.
- The slot is a bound method (not `partial`), as `_build_prs_menu` notes PySide6 does not pass `checked` to a `partial` slot on actions.
- The checked state is set before `toggled` is connected, so building the window writes nothing.

## ALGORITHM

```
act = self.menu("View").addAction(_PINNED_GROUP_TEXT)
act.setCheckable(True)
act.setChecked(_toggle_checked(self._engine, PINNED_GROUP_TOGGLE))
act.toggled.connect(self._on_pinned_group_toggled)
self.pinned_group_action = act
slot: ui_registry.apply_toggle(self._engine, PINNED_GROUP_TOGGLE, checked)
```

## DATA

`apply_toggle` returns the `set_filters` future; the slot discards it.
`hub.json` key remains `filters.show_favourites`.

## Tests first

- `tests/hub/core/test_ui_registry.py`: expected `TOOLBAR_TOGGLES` list no longer has `show_favourites`.
- `tests/hub/ui/test_window_chrome.py` (in `test_registries_build_the_window_chrome`, ~lines 126–131): replace the button checks with
  - `"show_favourites" not in window.toggle_actions`;
  - `act = window.pinned_group_action`; it is in `window.menu("View").actions()`, `act.text() == "Pinned && starred group"`, checkable, checked;
  - `act.setChecked(False)` → `engine.filters_set[-1] == Filters(show_bot=False, show_favourites=False)`;
  - a reopened window's `pinned_group_action` is unchecked.
- `tests/hub/ui/test_window_chrome.py` (in `test_snapshot_sets_launch_tooltips_only`, ~line 458):
  remove `"show_favourites"` from the `toggle_id` tuple; the toggle is no longer in `TOOLBAR_TOGGLES`.
