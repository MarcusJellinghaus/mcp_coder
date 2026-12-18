# Step 5 — View → Columns submenu

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Add a View → Columns submenu next to Theme that shares one builder with the header right-click menu.
Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/ui/main_window.py` — new `_fill_column_menu`, `_refresh_columns_menu`, attribute `columns_menu`; `_header_menu` and `_build_view_entries` use them; update the `_build_view_entries` docstring.
- `tests/hub/ui/test_main_window.py` — new tests.
- `docs/hub/requirements.md` — R-14.

## WHAT
```python
def _fill_column_menu(self, menu: QMenu) -> None:
    """Replace ``menu``'s entries with one checkable entry per column, in column order."""

def _header_menu(self) -> QMenu:          # unchanged contract: one action per column, column order
    menu = QMenu(self); self._fill_column_menu(menu); return menu

def _refresh_columns_menu(self) -> None:  # bound slot for aboutToShow
    self._fill_column_menu(self.columns_menu)
```

## HOW
- In `_build_view_entries`, right after `theme.build_theme_menu(view.addMenu("Theme"), …)` and before the first separator:
  `self.columns_menu = view.addMenu("Columns")`, fill it once, connect `self.columns_menu.aboutToShow` to `self._refresh_columns_menu`.
  The ▸ is Qt's submenu arrow; the text is just "Columns".
- Each entry's `toggled` connects to `partial(self._set_column_visible, column)` (as today), so both menus act identically; refilling on `aboutToShow` keeps the checks in sync with the tree.
- The header right-click (`_on_header_menu_requested`) stays; "Reset layout" stays the View menu's last entry.
- Existing tests calling `window._header_menu().actions()[col]` stay valid.

## ALGORITHM
```
_fill_column_menu(menu):
    menu.clear()
    for column, spec in enumerate(self._columns):
        entry = menu.addAction(spec.header); entry.setCheckable(True)
        entry.setChecked(not self.tree.isColumnHidden(column))
        entry.toggled.connect(partial(self._set_column_visible, column))
```

## DATA
No new persisted state; column visibility is saved as today via `_set_column_visible` → `_schedule_save`.

## TDD
In `tests/hub/ui/test_main_window.py` (using the `hub_window` fixture):
1. View menu: the action right after the "Theme" submenu action is a submenu titled "Columns"; the last View action is "Reset layout".
2. After `window.columns_menu.aboutToShow.emit()`, its entries' texts equal the ordered column headers, all checkable, checks = default visibility.
3. Unchecking an entry in View → Columns hides the column, and `_header_menu()` shows it unchecked.
4. Unchecking a column via `_header_menu()`, then `aboutToShow.emit()` → the View → Columns entry is unchecked.
Then implement until green.

## Docs
R-14: "Right-click the header, or use View → Columns, to show or hide columns; …".
