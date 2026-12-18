# Step 4 — Every dialog follows the hub zoom

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Add `follow_zoom` to `hub/ui/zoom.py` and call it from History, Build timeline, Legend, Label groups, text
dialogs, Star an issue… and Chores. Tests first. One commit.

## WHERE
- `src/mcp_coder/hub/ui/zoom.py` — `follow_zoom`, `set_zoomed_font`, private `_ZoomFollower`; add both public names to `__all__`; update the module docstring ("the tree, the footer, the Repos dialog and every dialog that calls `follow_zoom`; dialogs follow only, no own zoom input").
- `src/mcp_coder/hub/ui/legend.py` — `show_legend_dialog`.
- `src/mcp_coder/hub/ui/extra_labels_dialog.py` — `ExtraLabelsDialog.__init__`.
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `AddFavouriteDialog.__init__`.
- `src/mcp_coder/hub/ui/repo_dialog.py` — `show_chores_dialog`.
- `src/mcp_coder/hub/ui/text_dialog.py` — `show_text_dialog`.
- `src/mcp_coder/hub/ui/history_dialog.py` — `HistoryDialog`.
- `src/mcp_coder/hub/ui/build_timeline_dialog.py` — `BuildTimelineDialog`.
- Tests: `tests/hub/ui/test_zoom.py`, `tests/hub/ui/test_legend.py`, `tests/hub/ui/test_text_dialog.py`,
  `tests/hub/ui/test_history_dialog.py`, `tests/hub/ui/test_build_timeline_dialog.py`.

## WHAT
```python
def set_zoomed_font(widget: QWidget, level: float) -> None:
    """Set ``widget``'s font to the application font × ``level``."""

class _ZoomFollower(QObject):
    """Child of the followed widget; its bound slot is what ``changed`` connects to."""
    def __init__(self, apply: Callable[[float], None], parent: QObject) -> None: ...
    def on_changed(self, level: float) -> None: ...   # calls apply(level)

def follow_zoom(widget: QWidget, apply: Callable[[float], None] | None = None) -> None:
    """Apply the hub zoom to ``widget`` now and on every change; no-op without a controller."""
```
Dialog-specific `apply`:
- `HistoryDialog._apply_zoom(level)` / `BuildTimelineDialog._apply_zoom(level)`: `set_zoomed_font(self, level)`, then `self._fit_columns()`.
- `_fit_columns()` (new, both classes): the existing `for column in range(len(COLUMNS)): self.tree.resizeColumnToContents(column)` loop, moved out of `set_payload` / `set_phases`, which now call it.
- `show_text_dialog`: a nested `apply(level)` that calls `set_zoomed_font(dialog, level)` and `edit.setFont(zoomed_font(fixed, level))`, where `fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)` (the edit's own font blocks the dialog font).
- Legend, Label groups, Star an issue…, Chores: `follow_zoom(dialog)` with the default.

## HOW
- `ZoomController.changed` connects only to `_ZoomFollower.on_changed` (bound method of a `QObject` child of the dialog). Never connect a lambda / partial: on a `WA_DeleteOnClose` dialog that raised "Internal C++ object already deleted". The follower dies with the dialog, so Qt drops the connection.
- Call `follow_zoom` at the end of each dialog's construction (after its child widgets exist), before `show()`.
- No Ctrl+wheel / shortcuts in these dialogs. `ChartDialog`, `RepoDialog`, message boxes, context menus, filter popup and log dock unchanged. Fixed dialog sizes stay.
- `zoom.py` imports only PySide6, so the new imports cause no cycles.

## ALGORITHM
```
follow_zoom(widget, apply):
    # A QDialog is its own window: search from the parent first, as ChartDialog / RepoDialog do.
    zoom = find_zoom_controller(widget.parentWidget() or widget); if zoom is None: return
    apply = apply or partial(set_zoomed_font, widget)
    follower = _ZoomFollower(apply, widget)
    apply(zoom.level)
    zoom.changed.connect(follower.on_changed)
```

## DATA
`follow_zoom` returns `None`. No stored state beyond the follower child.

## TDD
Pattern: a parent `QWidget` (added to `qtbot`) owning a `ZoomController` (see `test_chart_dialog.py::test_zoom_follows_the_parent_windows_controller`).
Exception: `ExtraLabelsDialog` and `AddFavouriteDialog` need a `HubMainWindow` (`AddFavouriteDialog.__init__` reads
`window.model` and `window.tree`), so their factories use the `hub_window` fixture and drive the zoom through
`hub_window.zoom_controller` / `hub_window.set_zoom`, not a plain parent `QWidget`.
1. `test_zoom.py`: `zoom.announce(1.5)`; a `QDialog(parent)` with `WA_DeleteOnClose` + `follow_zoom(dialog)` → font = base × 1.5; `announce(2.0)` → base × 2.0; custom `apply` is called with the level.
2. `test_zoom.py`: close the dialog, wait until `destroyed` fired (`qtbot.waitUntil`), then `zoom.announce(1.25)` → no exception.
3. `test_zoom.py`: no controller anywhere → `follow_zoom` leaves the font unchanged.
4. `test_legend.py`: `show_legend_dialog(parent)` at 1.5 → dialog and `QTextBrowser` fonts are base × 1.5; `announce(1.0)` → base.
5. `test_text_dialog.py`: `show_text_dialog("t", "x", parent)` at 1.5 → the `QPlainTextEdit` font point size = fixed font × 1.5.
6. `test_zoom.py`: one test parametrized over a factory per remaining dialog — Label groups (`ExtraLabelsDialog`),
   Star an issue… (`AddFavouriteDialog`), Chores (`show_chores_dialog`), History (`HistoryDialog`), Build timeline
   (`BuildTimelineDialog`), each built with the minimal inputs its own test file already uses (Label groups and
   Star an issue… on `hub_window`, zoomed via `hub_window.set_zoom`; the others on the parent-`QWidget` pattern). At zoom 1.5 the
   dialog's font = base × 1.5; after `announce(2.0)` → base × 2.0.
7. `test_history_dialog.py` and `test_build_timeline_dialog.py`: with a payload shown (`set_payload` /
   `set_phases`), `announce(2.0)` → each column's width equals
   `max(tree.sizeHintForColumn(c), tree.header().sectionSizeHint(c))` at the new font (what
   `resizeColumnToContents` sets, i.e. `_fit_columns` ran) and is wider than before the zoom change.
Then implement until green; existing History / Build timeline / favourite / extra-labels / chores tests must still pass.
