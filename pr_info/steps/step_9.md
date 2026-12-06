# Step 9 — Main window: tree, column chooser, footer, window API, close hooks

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`. Implement step 9
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/ui/main_window.py`
- Modify `tests/hub/ui/conftest.py` (`hub_window` fixture)
- Create `tests/hub/ui/test_main_window.py`
- Modify `vulture_whitelist.py` (`closeEvent`, `fixture_hub_window`,
  `fixture_make_hub_window`)

## WHAT

```python
CloseHook = Callable[[], bool]          # True = keep the window open (hide instead)

class HubMainWindow(QMainWindow):
    def __init__(self, engine: HubEngineLike, bridge: QtSnapshotBridge,
                 options: HubOptions) -> None
    close_hooks: list[CloseHook]
    tree: QTreeView
    model: HubTreeModel
    def select_issue(self, key: IssueKey) -> bool
    def show_and_raise(self) -> None
    def closeEvent(self, event: QCloseEvent) -> None
    def _on_snapshot(self, snapshot: HubSnapshot) -> None
    def _render_footer(self, items: Sequence[FooterItem]) -> None
    def _header_menu(self) -> QMenu                       # column chooser, built on demand
```

## HOW

- Window title "mcp-coder hub". Central widget: `QTreeView` with
  `setUniformRowHeights(True)`, `setRootIsDecorated(True)`, `setAlternatingRowColors(False)`,
  `setSelectionBehavior(SelectRows)`, the model from step 5–7 over
  `sorted(engine.columns, key=order)` and `actions.ACTIONS` (module attribute, read
  here), `InlineButtonDelegate` on the `next_action` column.
- Header: `setSectionsMovable(False)`; initial widths `spec.width`; hidden when
  `not spec.default_visible`; sort indicator cleared (`setSortIndicator(-1, Ascending)`)
  before `tree.setSortingEnabled(True)` so the default order is the snapshot order.
- Column chooser: header `CustomContextMenu` → `_header_menu().exec(pos)`; one checkable
  `QAction` per column, toggling `tree.setColumnHidden`. `_header_menu` is separate so
  tests inspect it without `exec`.
- `bridge.snapshot_ready.connect(self._on_snapshot)` → `model.apply_snapshot(snapshot)`
  then `_render_footer(snapshot.footer)`.
- Footer: permanent `QLabel`s in the status bar, rebuilt per snapshot (few items):
  text, tooltip, and for `attention != NONE` a background from
  `tree_model.ATTENTION_COLOURS` via stylesheet. Transient messages (step 10) use
  `statusBar().showMessage`, so the footer stays visible.
- `select_issue`: `model.index_of(key)`; if valid → `tree.setCurrentIndex`,
  `tree.scrollTo`, return True.
- `show_and_raise`: `showNormal()` if minimised else `show()`, `raise_()`,
  `activateWindow()`.
- `closeEvent`: if any hook returns True → `event.ignore()`, `self.hide()` (the engine
  keeps running; nothing stops it); else accept. Engine stop is `run_hub`'s job (step 14).
- `options` is stored for the toolbar (step 11).
- The window exposes read-only properties `engine` and `bridge` (tests and extensions
  use them).
- `tests/hub/ui/conftest.py`: a factory fixture `make_hub_window(qtbot, tmp_path)`
  returning `build(engine=None, options=HubOptions()) -> window`: default engine
  `FakeEngine(settings_path=tmp_path / "hub.json")`, `bridge = QtSnapshotBridge()`,
  `engine.on_snapshot = bridge.on_snapshot`, `HubMainWindow(engine, bridge, options)`,
  `qtbot.addWidget(window)`. A `hub_window` fixture = `make_hub_window()`. All Qt /
  `hub.ui` imports inside the fixture bodies; return types `Any`.

## ALGORITHM

```
closeEvent(event):
    if any(hook() for hook in list(self.close_hooks)): event.ignore(); self.hide(); return
    event.accept()
```

## DATA

- Footer labels: `list[QLabel]` kept on the window, replaced each snapshot.

## Tests (write first, `hub_ui_integration`)

- Window opens (`qtbot.waitExposed`), title set, tree has `len(COLUMNS)` columns.
- A snapshot emitted by `FakeEngine.emit_next()` renders (`qtbot.waitUntil` row count);
  a label-only `GroupNode` shows its header with the members as children.
- Footer: a snapshot with `FooterItem("Last fetch 12:00", "repo: 12:00", Attention.RED)`
  → a status-bar label with that text and tooltip, and a stylesheet with the red colour.
- Column chooser lists every header; unchecking hides the column; a spec with
  `default_visible=False` starts hidden (monkeypatch `FakeEngine.columns`).
- `select_issue(key)` selects the row; unknown key → False.
- Close hook returning True: `window.close()` → window hidden, `engine.stopped` False;
  hook returning False → closes.
