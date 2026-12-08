# Step 7 — UI: header filter icon, View → Clear all filters, extension registration

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` exactly.
> First run the precondition check. Write the tests first, then the code. Run format,
> pylint, mypy, vulture, the fast pytest set and the full `hub_ui_integration` set;
> everything must pass. One commit.

## Precondition

`mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "0", "tests/hub/ui/test_qt_smoke.py"], markers=["hub_ui_integration"])`
must report 1 passed. If it fails or skips (Qt missing): write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/hub/ui/filter_header.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — register the extension
- `vulture_whitelist.py` — add `_.drawControl` to the existing line with `_.eventFilter`
- `docs/hub/architecture.md` §3 — "menu entries bound to an action id (F8)" → drop "(F8)"
- New test: `tests/hub/ui/test_filter_header.py` (hub_ui_integration header as in step 6)
- No edit to `main_window.py`.

## WHAT

```python
GLYPH = "▾"
ICON_WIDTH = 14
ACTIVE_COLOUR = QColor("#0b5ed7")

class FilterHeaderStyle(QProxyStyle):
    """Paints a filter glyph in filterable header sections and opens their popup.

    Also the event filter of the header viewport: left press / release on a painted
    glyph is consumed and opens the popup; everything else passes through.
    """

    def __init__(self, columns: Sequence[ColumnSpec], on_click: Callable[[int, QPoint], None]) -> None:
        super().__init__()          # never QProxyStyle(app.style()): that takes ownership
        self.active: set[str] = set()          # filtered column ids
        self.icon_rects: dict[int, QRect] = {} # section -> glyph rect, viewport coords

    def drawControl(self, element, option, painter, widget=None) -> None: ...
    def eventFilter(self, watched: QObject, event: QEvent) -> bool: ...

def install(window: HubMainWindow, bridge: QtSnapshotBridge, app: QApplication, engine: HubEngineLike) -> None:
    """Decorate the window's header, follow snapshots, add View → Clear all filters."""
```

## HOW

- `columns = sorted(engine.columns, key=lambda s: s.order)` — same order as the window
  (stable sort keeps `COLUMNS` order for PR / Jenkins, both 45). Section index = list index
  (sections are not movable).
- `install`: `style = FilterHeaderStyle(columns, on_click)`; `style.setParent(window)`;
  `header = window.tree.header()`; `header.setStyle(style)`;
  `header.viewport().installEventFilter(style)`;
  `bridge.snapshot_ready.connect(on_snapshot)` where `on_snapshot` sets
  `style.active = set(snapshot.column_filters)` and calls `header.viewport().update()`
  (this closure is the Python reference that keeps `style` alive); `on_click(section, pos)`
  calls `show_filter_popup(window, engine, columns[section], pos)` — the popup stays alive
  through its parent `window` (step 6), so the returned reference need not be kept;
  `window.menu("View").addAction("Clear all filters")` whose `triggered` calls
  `engine.set_column_filters({})`.
- `extensions/__init__.py`: import `filter_header`, append
  `UiExtension("column_filters", filter_header.install)` to `UI_EXTENSIONS`.
- Qt override names: add `# pylint: disable=invalid-name` on the method lines only if pylint flags them.

## ALGORITHM

```
drawControl(element, option, painter, widget):
    if element != CE_HeaderLabel or not isinstance(option, QStyleOptionHeader) or section not filterable:
        return super().drawControl(...)
    icon = QRect(option.rect.right() - ICON_WIDTH + 1, option.rect.top(), ICON_WIDTH, option.rect.height())
    label = QStyleOptionHeader(option); label.rect = option.rect.adjusted(0, 0, -ICON_WIDTH, 0)
    super().drawControl(element, label, painter, widget)
    painter.save(); bold + ACTIVE_COLOUR if columns[section].id in active; drawText(icon, AlignCenter, GLYPH); painter.restore()
    icon_rects[section] = icon

eventFilter(watched, event):
    if event.type() not in (MouseButtonPress, MouseButtonRelease) or event.button() != LeftButton: return False
    pos = event.position().toPoint(); section = watched.parent().logicalIndexAt(pos)   # header
    if section not in icon_rects or not icon_rects[section].contains(pos): self._pressed = None; return False
    if press: self._pressed = section; return True
    if self._pressed == section: on_click(section, watched.mapToGlobal(icon_rects[section].bottomLeft()))
    self._pressed = None; return True
```

The label rect (`SE_HeaderLabel`) already excludes the sort indicator and the section
margins, so the glyph stays clear of the sort arrow and the resize grip. Checking
`logicalIndexAt(pos)` ignores stale rects of hidden sections.

## DATA

- `style.icon_rects`: filled for Repo, Status, PR, Jenkins sections once painted; never for
  Issue, Title, Next Action.
- `style.active`: ids from the last `snapshot_ready` snapshot's `column_filters`.

## Tests first (`tests/hub/ui/test_filter_header.py`)

Helper: `make_hub_window()` (FakeEngine), `window.show()`, `qtbot.waitExposed(window)`,
`header.viewport().repaint()`; find the style via `window.tree.header().style()`.

- `icon_rects` sections map to exactly `{"repo", "status", "pr", "jenkins"}`.
- Left click (`qtbot.mouseClick(header.viewport(), LeftButton, pos=rect.center())`) on the
  Repo glyph opens a popup — `window.findChild(FilterPopup)` returns it and it is visible
  (`qtbot.waitUntil(popup.isVisible)`) — and leaves `header.sortIndicatorSection()`
  unchanged; a left click on the Repo label centre changes the sort indicator to that section.
- A right-button press on a glyph returns `False` from `style.eventFilter` (column chooser
  keeps working).
- Highlight follows snapshots: emit a snapshot with `column_filters={"repo": ("b",)}` →
  `style.active == {"repo"}`; next snapshot without → `set()`.
- View menu has "Clear all filters"; triggering it records `{}` in
  `engine.column_filters_set`.
- H1b state still restores: save a table state (sort on Title descending, a width, Status
  hidden) with `window.save_table()`, build a second window on the same `FakeEngine`
  settings, assert sort, width and hidden column are restored.
- Real-engine flow (the issue's UI filter test): create `QtSnapshotBridge()` first, then
  `engine_factory(repos=make_registry("a", "b"), sources=[FakeSource(result=SourceResult(issues=issue_facts(1, repo="owner/a") | issue_facts(2, repo="owner/b")))], columns=COLUMNS, on_snapshot=bridge.on_snapshot)`,
  `HubMainWindow(engine, bridge, HubOptions())` (`qtbot.addWidget`), `engine.start()`,
  `qtbot.waitUntil` both rows are in the model; click the Repo glyph, get the popup with
  `window.findChild(FilterPopup)` and check it is visible, uncheck `b` in it, click OK; `qtbot.waitUntil` the model lists only the repo `a` row; the engine's
  settings hold `column_filters == {"repo": ["b"]}`; with `segments=footer.SEGMENTS`
  passed to `engine_factory`, the window's footer shows "1 filter active".
- Hidden column keeps its filter (same real-engine setup, filter `repo: ["b"]` set as above):
  `window.tree.setColumnHidden(<Repo section>, True)`, then force a re-publish without a poll
  (`engine.set_view_mode(engine.snapshot.view_mode.id).result(5)`) and `qtbot.waitUntil` the
  new snapshot is applied; the model still lists only the repo `a` row and
  `engine.snapshot.column_filters == {"repo": ("b",)}`.
