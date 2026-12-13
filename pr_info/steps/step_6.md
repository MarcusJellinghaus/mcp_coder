# Step 6 — Chart window, UI handler and snapshot extension

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only. It uses
`chart_payload` (step 3), the action id `dependency_chart` (step 4) and `layout_chart` / `item_at`
(step 5). Model the dialog plumbing on `src/mcp_coder/hub/ui/history_dialog.py` and the zoom follow on
`RepoDialog` in `src/mcp_coder/hub/ui/repo_dialog.py`. Write the tests first. One commit.

## WHERE

- New `src/mcp_coder/hub/ui/chart_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py`
- New `tests/hub/ui/test_chart_dialog.py` (`pytestmark = pytest.mark.hub_ui_integration`,
  `importorskip` of `pytestqt` and `PySide6.QtWidgets`, as `test_history_dialog.py`)

## WHAT

```python
DIALOGS: list[ChartDialog] = []
"""Open dependency charts; tests clear it."""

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
    closed: bool                     # group no longer open: stops updating
    def set_payload(self, payload: ChartPayload) -> None: ...
    def on_snapshot(self, snapshot: HubSnapshot, catalogue: LabelCatalogue) -> None: ...
    def apply_zoom(self, level: float) -> None: ...

def notes_html(payload: ChartPayload, dark: bool, closed: bool) -> str: ...

def open_dependency_chart(
    result: ActionResult, key: IssueKey | None, repo: RepoName | None,
    engine: HubEngineLike, run_action: RunAction,
) -> None: ...   # UI_ACTIONS handler

def install(window: HubMainWindow, bridge: QtSnapshotBridge, app: QApplication,
            engine: HubEngineLike) -> None: ...   # UiExtension
```

## HOW

- **Canvas**: metrics from `self.fontMetrics()` (row height ≈ 1.6 × line height, step width from
  `"Step 00"`, label width = max over items of `depth * indent + advance(label text)` + padding);
  `layout_chart` cached on `set_payload` / `FontChange`; `setMinimumSize` from the layout.
  Paint: step header texts, label `"{ref} {title}  {status}"` (append `"(cycle)"` for `in_cycle`),
  node bars by colour class (critical / slack / neutral), summary bars in `summary`, a `cycle`-coloured
  outline on cycle members, arrows as polylines with a small triangular head, `Qt.DashLine` when
  `dashed`. `dark = is_dark(self.palette())` (`hub/ui/theme.py`). No emoji anywhere.
- **Double-click**: `item_at(layout, x, y)` → the item's `url` → `QDesktopServices.openUrl(QUrl(url))`
  (not the `open_issue` action: members need not be rows).
- **Dialog**: non-modal, `WA_DeleteOnClose`, title `Dependency chart — {ref of group}`;
  `QScrollArea` holding the canvas, a rich-text `QLabel` from `notes_html`, a Close button.
  `notes_html`: legend (colour swatches as `<span style="background:...">&nbsp;&nbsp;&nbsp;</span>` for
  critical path / has slack / no slack, off the critical path / summary span; text for arrow =
  "blocks", dashed = "link to or from a parent (no effect on steps)", "(cycle)" marker), then cycle
  lines, then `"{ref}: {line}"` for every item's `outside` lines, then the note "group no longer open —
  not updating" when closed. Rebuilt on `PaletteChange`.
- **Zoom**: `zoom = find_zoom_controller(parent)`; with one, `apply_zoom(zoom.level)` and
  `zoom.changed.connect(self.apply_zoom)`; `apply_zoom` sets `zoomed_font(QApplication.font(), level)`
  on the dialog (canvas relayouts on `FontChange`).
- **Refresh** (`on_snapshot`): skip when `closed`;
  `new = chart_payload(snapshot, (payload.anchor, *payload.members), catalogue)`; `None` → `closed =
  True`, show the note, keep the last chart; `new != payload` → `set_payload(new)`. Never calls
  `run_action` (every action's finish publishes a snapshot: it would loop).
- **Handler** `open_dependency_chart`: not ok or no key → return; payload not a `ChartPayload` →
  `TypeError`. Reuse the first dialog in `DIALOGS` whose `payload.members` contains `key` (set the new
  payload, `closed = False`), else create one: parent `QApplication.activeWindow()`, but never another
  `ChartDialog` (use its `parentWidget()`); append to `DIALOGS`; remove on `finished` / `destroyed`;
  `keep_until_finished(dialog)` without a parent. Then un-minimise, `show`, `raise_`, `activateWindow`.
- **Extension** `install`: load `load_label_catalogue()` once into a module variable; connect
  `bridge.snapshot_ready` to `_on_snapshot(snapshot)`, which calls `on_snapshot(snapshot, catalogue)`
  on every dialog in `list(DIALOGS)`.
- **Registration** in `extensions/__init__.py`: `"dependency_chart": open_dependency_chart` in
  `UI_ACTIONS`; `UiExtension("dependency_chart", chart_dialog.install)` in `UI_EXTENSIONS`.

## ALGORITHM (on_snapshot)

```
if self.closed: return
new = chart_payload(snapshot, (self.payload.anchor, *self.payload.members), catalogue)
if new is None: self.closed = True; refresh notes; return
if new != self.payload: self.set_payload(new)
```

## DATA

`DIALOGS: list[ChartDialog]`; dialog state = `payload` + `closed`.

## Tests (write first)

Autouse fixture clears `DIALOGS` before and closes / clears after (like `test_history_dialog.py`).
Payloads built with `chart_payload` over a small chained group.

- handler with an ok result opens one non-modal dialog; a second call for another member of the same
  group reuses it (`len(DIALOGS) == 1`); a failed result opens nothing; a wrong payload type raises.
- right-click menu on a chained issue row shows "Dependency chart" (via `window.row_menu`, with a
  `FakeActionRunner` result) and opens the dialog.
- `_on_snapshot` with a changed group updates `payload`; an identical snapshot leaves the payload object
  unchanged; anchor closed → follows the next member; no chartable group left → `closed` and the note
  in the label text, later snapshots ignored.
- zoom: a `ZoomController` on the parent window; `announce(1.5)` changes the dialog font size.
- double-click on a bar opens the item's url (the `opened_urls` fixture used by
  `test_history_dialog.py`).
- `notes_html` lists every legend entry, cycle lines and outside-blocker lines; light and dark use
  different swatch colours; `canvas.grab()` is not null in both palettes.
- `extensions.UI_ACTIONS["dependency_chart"] is open_dependency_chart` and `"dependency_chart"` in the
  `UI_EXTENSIONS` ids.
