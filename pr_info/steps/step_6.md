# Step 6 — Chart window: canvas, dialog, legend, zoom, double-click

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. It uses
`chart_payload` (step 3) and `layout_chart` / `item_at` (step 5). The handler, the `DIALOGS` registry,
snapshot refresh and registration follow in step 7. Model the zoom follow on `RepoDialog` in
`src/mcp_coder/hub/ui/repo_dialog.py` and the dialog shape on `src/mcp_coder/hub/ui/history_dialog.py`.
Write the tests first. One commit.

## WHERE

- New `src/mcp_coder/hub/ui/chart_dialog.py`
- New `tests/hub/ui/test_chart_dialog.py` (`pytestmark = pytest.mark.hub_ui_integration`,
  `importorskip` of `pytestqt` and `PySide6.QtWidgets`, as `test_history_dialog.py`)

## WHAT

```python
COLOURS: dict[str, tuple[str, str]]
"""Role -> (light, dark) colour: "critical", "slack", "neutral", "summary", "arrow", "cycle", "grid"."""

def colour(role: str, dark: bool) -> QColor: ...

class ChartCanvas(QWidget):
    def set_payload(self, payload: ChartPayload) -> None: ...   # relayout + update
    def paintEvent(self, event: QPaintEvent) -> None: ...
    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None: ...  # item_at -> open url
    def changeEvent(self, event: QEvent) -> None: ...  # FontChange -> relayout; PaletteChange -> update

class ChartDialog(QDialog):
    def __init__(self, payload: ChartPayload, parent: QWidget | None = None) -> None: ...
    payload: ChartPayload
    closed: bool                     # False here; set by the refresh of step 7
    def set_payload(self, payload: ChartPayload) -> None: ...   # canvas + notes
    def apply_zoom(self, level: float) -> None: ...

def notes_html(payload: ChartPayload, dark: bool, closed: bool) -> str: ...
```

## HOW

- **Canvas**: metrics from `self.fontMetrics()` (row height ≈ 1.6 × line height, step width from
  `"Step 00"`, label width = max over items of `depth * indent + advance(label text)` + padding);
  `layout_chart` cached on `set_payload` / `FontChange`; `setMinimumSize` from the layout.
  Paint: step header texts, label `"{ref} {title}  {status}"` (append `"(cycle)"` for `in_cycle`),
  every bar in `colour(colour_role(item), dark)` (`colour_role` from `chart_layout`, step 5: no colour
  choice inside `paintEvent`), a `cycle`-coloured
  outline on cycle members, arrows as polylines with a small triangular head, `Qt.DashLine` when
  `dashed`. `dark = is_dark(self.palette())` (`hub/ui/theme.py`). No emoji anywhere.
- **Double-click**: `item_at(layout, x, y)` → the item's `url` → `QDesktopServices.openUrl(QUrl(url))`
  (not the `open_issue` action: members need not be rows).
- **Dialog**: non-modal, `WA_DeleteOnClose`, title `Dependency chart — {ref of group}`;
  `QScrollArea` holding the canvas, a rich-text `QLabel` from `notes_html`, a Close button.
  `notes_html`: legend (colour swatches as `<span style="background:...">&nbsp;&nbsp;&nbsp;</span>` for
  critical path / has slack / no slack, off the critical path / summary span; text for arrow =
  "blocks", dashed = "link to or from a parent (no effect on steps)", "(cycle)" marker), then cycle
  lines, then the `payload.unplaced` lines (links without a bar to draw from or to), then
  `"{ref}: {line}"` for every item's `outside` lines, then the note "group no longer open —
  not updating" when `closed`. Rebuilt on `PaletteChange`.
- **Zoom**: `zoom = find_zoom_controller(parent)`; with one, `apply_zoom(zoom.level)` and
  `zoom.changed.connect(self.apply_zoom)`; `apply_zoom` sets `zoomed_font(QApplication.font(), level)`
  on the dialog (canvas relayouts on `FontChange`).

## DATA

Dialog state = `payload` + `closed` (always `False` in this step).

## Tests (write first)

Payloads built with `chart_payload` over a small chained group; dialogs constructed directly
(`ChartDialog(payload)`), added to `qtbot`.

- the dialog is non-modal, titled with the group ref; `set_payload` with a changed payload updates
  `payload` and the canvas minimum size.
- zoom: a `ZoomController` on the parent window; `announce(1.5)` changes the dialog font size.
- double-click on a bar opens the item's url (the `opened_urls` fixture of `tests/hub/ui/conftest.py`).
- `notes_html` lists every legend entry, cycle lines and outside-blocker lines; the "group no longer
  open" note only with `closed=True`; light and dark use different swatch colours.
- `notes_html` for a group with an open epic whose span is empty (its children all closed) that blocks
  a node: the note text contains `#epic blocks #node`.
- `canvas.grab()` is not null in both palettes.
