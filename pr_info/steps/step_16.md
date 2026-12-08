# Step 16 — Fit-to-screen and View → Reset layout

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_16.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- New `src/mcp_coder/hub/ui/layout.py`
- `src/mcp_coder/hub/ui/persistence.py`, `main_window.py`
- Tests: new `tests/hub/ui/test_layout.py`, `tests/hub/ui/test_persistence.py`

## WHAT
```python
# layout.py
TITLE_MIN_WIDTH = 200
def fit_title(tree: QTreeView, title_column: int, min_width: int) -> None
class TitleFitter(QObject):            # event filter on tree.viewport(): Resize → fit_title
    def __init__(self, tree: QTreeView, title_column: int, min_width: Callable[[], int]) -> None
    def eventFilter(self, obj: QObject, event: QEvent) -> bool

# persistence.py
FLEX_COLUMN = "title"                  # never persisted: table_state omits its width, restore_table skips it

# main_window.py
def apply_default_layout(self) -> None
def reset_layout(self) -> None
```
- View menu: separator + "Reset layout" (added after `_install_extensions`, so it is last).

## HOW
- `QHeaderView.setStretchLastSection(False)`; Title is a normal Interactive section sized by `fit_title` (not `Stretch`).
- `fit_title` runs on: viewport resize (`TitleFitter`), a non-Title column resize, column show / hide, after restore and after `apply_default_layout`. It blocks header signals while setting the width, so no save is scheduled.
- Header `sectionResized` handler ignores the Title section; other sections schedule the save and call `fit_title`.
- `apply_default_layout`: spec widths and `default_visible`, sort indicator cleared, each dock to `DockSpec.default_visible`, toolbar back to the top area, window geometry set to fit `screen().availableGeometry()` (`setGeometry` only), then `fit_title`. It never calls `show()` / `showMaximized()` / `showNormal()`: it also runs during construction, and the `--minimized` tray path in `hub/ui/app.py` needs the window to stay hidden.
- Startup: nothing saved in `window` → `apply_default_layout` geometry part; saved state is applied on top as today.
- `reset_layout`: `settings.update(TABLE_KEY, lambda _: None, notify=False)`, same for `WINDOW_KEY`, then `apply_default_layout()` (step 17 adds the zoom reset).

## ALGORITHM
```
fit_title:
  others = sum(tree.columnWidth(c) for c in visible columns if c != title_column)
  target = max(min_width, tree.viewport().width() - others)
  if tree.columnWidth(title_column) != target:
      header.blockSignals(True); tree.setColumnWidth(title_column, target); header.blockSignals(False)
```

## DATA
`table_state` columns entry for `title`: `{"visible": bool}` only.

## Tests
- Viewport wider → Title grows; narrower → Title shrinks down to `TITLE_MIN_WIDTH`, then stays (horizontal scroll bar accepted).
- Viewport resize schedules no save (save timer inactive).
- `table_state` has no Title width; `restore_table` ignores a saved Title width.
- A window constructed with no saved layout is not visible (`isVisible() is False`) and its geometry lies within the screen's available geometry.
- Reset layout: `table` / `window` cleared in settings, spec widths and visibility back, docks back to default visibility (a shown Log dock is hidden again).

## Commit
`feat(hub): Title takes the leftover width, View → Reset layout`
