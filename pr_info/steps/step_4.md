# Step 4 — Details… row-menu entry

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 4** from `pr_info/steps/step_4.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

Every row's right-click menu ends with **Details…**, after a separator when core actions come
before it. Details… opens a read-only text dialog with Copy showing `row_details_text(row)`.
This also works on rows without any core Action. It is UI-only, not a core Action
(Decisions 1, 10, 16).

## WHERE

- `src/mcp_coder/hub/ui/window_actions.py` — `row_menu`, new slot `_show_details`, module docstring

## WHAT

```python
DETAILS_LABEL = "Details…"
"""Text of the last row-menu entry."""

def row_menu(self, index: QModelIndex | QPersistentModelIndex) -> QMenu | None:
    """... Returns: core actions in registry order, a separator, then Details…;
    ``None`` only for a label-only group or an invalid index."""

def _show_details(self, row: RowView, _checked: bool = False) -> None:
    """Slot of Details…: the row's details in a read-only dialog with Copy."""
```

## HOW

- Import `row_details_text` and `key_text` from `..core.diagnostics`. Importing from `hub/ui`
  is allowed; core must never import diagnostics.
- Import `show_text_dialog` from `.text_dialog`.
- Connect `entry.triggered` with `partial(self._show_details, row)`, the same pattern as
  `_on_menu_entry`.
- Dialog title: `f"Details — {key_text(row.key)}"`. Call `show_text_dialog(title, text, self, copy=True)`.

## ALGORITHM

```
row = self.model.row_view(index)
if row is None: return None
menu = QMenu(self)
for action in self._row_actions(row): add entry → _on_menu_entry
if menu.actions(): menu.addSeparator()
details = menu.addAction(DETAILS_LABEL); details.triggered.connect(partial(self._show_details, row))
return menu
```

## DATA

- `menu.actions()` texts: `[<core labels…>, "", "Details…"]` (the separator's text is `""`),
  or `["Details…"]` without core actions.

## Tests (write first) — `tests/hub/ui/test_window_actions.py`

- A row without applying actions (e.g. one action with `applies=_never`) gets a menu whose only
  entry is "Details…".
- With applying actions, the last entry is "Details…" and the one before it
  `isSeparator()`.
- Monkeypatch `mcp_coder.hub.ui.window_actions.show_text_dialog` with a spy, then trigger
  Details…. The spy receives the title `"Details — <repo>#<n>"`, the text
  `row_details_text(row)`, the parent `window` and `copy=True`. The engine runner gets no call.
- Update the tests that pin the full entry list:
  - `test_row_menu_lists_applicable_row_actions` (or whatever the test at
    ~line 150 is called) expects `["Second", "First", "", "Details…"]`.
  - `test_row_menu_none_for_label_only_group` still passes: label-only → `None`, child → menu.
- Check the other `row_menu(` callers (`test_history_dialog.py`,
  `test_interactive_launch_ui.py`, `test_jenkins_column.py`, `test_pr_column.py`) for
  index-based or `is None` assertions that now break, and update them. Text-based lookups
  stay valid.
