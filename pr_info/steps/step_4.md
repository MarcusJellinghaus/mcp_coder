# Step 4 — `hub_ui_integration` test for the Tasks column

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`:
> add the one UI integration test. No production code changes. Run pylint,
> pytest (fast unit tests, `-n auto`) and mypy; format; one commit.

## Precondition

`TASKS_COLUMN` is registered in `src/mcp_coder/hub/core/columns/__init__.py`
(step 3). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `tests/hub/ui/test_tasks_column.py`

## WHAT

```python
pytestmark = pytest.mark.hub_ui_integration
pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

COL = {c.id: i for i, c in enumerate(sorted(COLUMNS, key=lambda c: c.order))}

def test_tasks_column_hidden_then_shown_from_header_menu(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None: ...
```

## HOW

Reuse the H1b fixtures the other `tests/hub/ui` tests use: `FakeEngine`
(real `COLUMNS`), `make_hub_window`, `make_snapshot`, `make_row`. Read the
saved file with `json.loads(path.read_text(encoding="utf-8"))` as
`test_persistence.py` does.

## ALGORITHM

```
path = tmp_path / "hub.json"; write {"table": {"columns": {"title": {"visible": True, "width": 300}}}}
row = make_row(cells=CellMap({"tasks": TaskCount(2, 3, ("a", "b"))}))
engine = FakeEngine([make_snapshot(rows=[row])], settings_path=path); window = make_hub_window(engine)
engine.emit_next(); wait until one row; assert column hidden and menu entry unchecked
window._header_menu().actions()[COL["tasks"]].setChecked(True); assert column shown
assert model text == "2 open / 3"; wait until saved table.columns.tasks == {"visible": True, ...}
```

## DATA

Saved state checked: `saved["table"]["columns"]["tasks"]["visible"] is True`.

## Notes

PySide6 is not in the MCP check environment: the test is skipped locally by
`importorskip` and runs in CI. It must still pass pylint and mypy locally.
