# Step 12 — Persistence (`hub.json` table / window state)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_12.md`. Implement step 12
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/ui/persistence.py`
- Modify `src/mcp_coder/hub/ui/main_window.py`
- Create `tests/hub/ui/test_persistence.py`

## WHAT

```python
TABLE_KEY = "table"
WINDOW_KEY = "window"
SAVE_DELAY_MS = 500

def table_state(tree: QTreeView, columns: Sequence[ColumnSpec]) -> dict[str, Any]
def restore_table(tree: QTreeView, columns: Sequence[ColumnSpec], state: Mapping[str, Any]) -> None
def window_state(window: QMainWindow) -> dict[str, str]
def restore_window(window: QMainWindow, state: Mapping[str, Any]) -> None

# main_window.py
def save_table(self) -> None          # debounce target
def save_state(self) -> None          # table + window; on close and (step 14) aboutToQuit
def _restore_state(self) -> None      # last step of __init__, after UI extensions
```

## HOW

- Writes: `engine.settings.update(KEY, lambda _old: value, notify=False)` (no re-publish).
- Debounce: one single-shot `QTimer(SAVE_DELAY_MS)` restarted on
  `header.sectionResized`, `header.sortIndicatorChanged` and column chooser toggles;
  timeout → `save_table()`.
- `closeEvent`: when the close is accepted (no hook keeps it open) → `save_state()`.
- `_restore_state()` is the last call in `__init__` (after `_install_extensions`), so the
  saved state applies on top of what an extension set up on the header.
- Unknown column ids in the saved state are ignored; columns missing from it keep their
  spec defaults (robust to added / removed columns).
- View mode and filters are already persisted by the engine (`set_view_mode`,
  `set_filters`); nothing extra here. `--no-launch` is not stored.

## ALGORITHM

```
table_state: {"columns": {spec.id: {"visible": not hidden(i)} | ({"width": tree.columnWidth(i)} if not hidden(i) else {})},
              # hidden column: no width (Qt reports 0); restore keeps its spec / last width
              "sort": {"column": columns[s].id if (s := header.sortIndicatorSection()) >= 0 else None,
                       "order": "desc" if header.sortIndicatorOrder() == Descending else "asc"}}
restore_table: per spec with a saved entry → setColumnWidth (only when "width" is saved and > 0),
               then setColumnHidden;
               sort column id found → tree.sortByColumn(i, order)
window_state:  {"geometry": b64(saveGeometry()), "state": b64(saveState())}
restore_window: restoreGeometry(b64decode(...)); restoreState(b64decode(...)) — skip missing / invalid
```

## DATA

`hub.json`:
```json
"table": {"columns": {"title": {"visible": true, "width": 300}}, "sort": {"column": "status", "order": "desc"}},
"window": {"geometry": "<base64>", "state": "<base64>"}
```

## Tests (write first, `hub_ui_integration`)

Restart = close window 1, build window 2 over a new `FakeEngine` on the same
`settings_path` (`make_hub_window`):
- sort column / order, hidden column, a width survive; a saved entry for an unknown
  column id is ignored; a new column absent from the state uses its spec defaults;
- hidden column width: hide a column in window 1, save, restore in window 2, show the
  column again (`setColumnHidden(i, False)`) → `tree.columnWidth(i) > 0`;
- filters (toolbar toggle) and view mode survive (through the engine's store);
- a fake dock (monkeypatched `DOCKS`) hidden in window 1 is hidden in window 2;
  moved to the left area in window 1 → left area in window 2;
- geometry: `resize(900, 500)` survives;
- with a fake `UI_EXTENSIONS` entry that decorates the header (sets a stylesheet and
  installs an event filter on `tree.header()`), the table state still survives and the
  header object is the same instance as before the extension ran;
- debounce: after a resize, `qtbot.waitUntil` the `table` key appears in `hub.json`
  without closing;
- `update` is called with `notify=False` (spy on the store or check no on-change call).
