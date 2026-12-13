# Step 6 — Qt dialog + View → "Also show labels…" menu entry

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only.
Steps 1–5 are done. Write the tests first, then the code. One commit: tests +
implementation, checks passing.

## WHERE
- Rename `_find_window` → `find_window` in `src/mcp_coder/hub/ui/favourite_dialog.py` (use the `rename_symbol` refactoring tool) and add `find_window` to its `__all__`
- Create `src/mcp_coder/hub/ui/extra_labels_dialog.py`
- Modify `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS`)
- Modify `src/mcp_coder/hub/core/ui_registry.py` (`MENU_ENTRIES`)
- Modify `tests/hub/core/test_ui_registry.py` (pinned `MENU_ENTRIES`)
- Create `tests/hub/ui/test_extra_labels_dialog.py` (model it on `tests/hub/ui/test_favourite_dialog.py`, same `hub_ui_integration` marker)

## WHAT
```python
# ui_registry.MENU_ENTRIES, after the "add_favourite" entry
MenuEntry("View", "extra_labels", "Also show labels…", 45, "extra_labels_dialog"),

# hub/ui/extra_labels_dialog.py
class ExtraLabelsDialog(QDialog):
    """Checkable list of labels; OK saves the ticked ones through the engine."""
    def __init__(self, payload: ExtraLabelsPayload, window: HubMainWindow, engine: HubEngineLike) -> None: ...
    def ticked(self) -> list[str]: ...       # ticked labels in list order
    def _on_ok(self) -> None: ...            # engine.set_extra_labels(self.ticked()); self.accept()

def open_extra_labels_dialog(
    result: ActionResult, key: IssueKey | None, repo: RepoName | None,
    engine: HubEngineLike, run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``extra_labels_dialog``: show the dialog (non-modal, deleted on close)."""

# extensions.UI_ACTIONS
"extra_labels_dialog": open_extra_labels_dialog,
```

## HOW
- Dialog: title "Also show labels", `QListWidget` named `labels`; one `QListWidgetItem` per `payload.labels`, `ItemIsUserCheckable`, checked when its casefold is in `{c.casefold() for c in payload.chosen}`; `QDialogButtonBox` OK / Cancel. No search, no select-all.
- Handler mirrors `open_add_favourite_dialog`: failed result → nothing; ok without `ExtraLabelsPayload` → `TypeError`; no window (`find_window()` is `None`) → nothing.
- The engine future is not awaited: its publish updates the tree.
- `favourite_dialog.py` docstring note ("Never imports `main_window` at module level") applies to the new module too: import `find_window` from `.favourite_dialog`.

## DATA
OK with `bug` and `hub` ticked → `engine.set_extra_labels(["bug", "hub"])` (display order = alphabetical casefolded, as the payload is sorted).

## Tests
- `test_ui_registry.py`: add the new entry to the pinned list.
- `test_extra_labels_dialog.py` (`FakeEngine`):
  - items listed in payload order, saved ones checked (case-insensitive);
  - OK records `extra_labels_set == [[...ticked in display order...]]` and closes;
  - Cancel records nothing;
  - unticking everything saves `[]`;
  - handler: failed result opens nothing, wrong payload raises `TypeError`;
  - `UI_ACTIONS["extra_labels_dialog"] is open_extra_labels_dialog` and the View menu has "Also show labels…".
- Existing `test_favourite_dialog.py` still passes after the rename (update any monkeypatch of `_find_window`).
