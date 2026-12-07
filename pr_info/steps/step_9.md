# Step 9 — `hub_ui_integration` test: PR column, tint, `open_pr`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
> Precondition: the `make_hub_window` fixture exists in
> `tests/hub/ui/conftest.py`; if not, write one line to
> `pr_info/.blocked.txt` and stop. Follow the style of
> `tests/hub/ui/test_window_actions.py`. Test only, no production change
> (unless the test exposes a real bug). Run the test with
> `markers=["hub_ui_integration"]` and the path
> `tests/hub/ui/test_pr_column.py`; if PySide6 / pytest-qt are not installed
> the module skips — then also run pylint and mypy on it. Format with
> `run_format_code`. One commit: "test(hub): UI test for PR column and open_pr".

## WHERE

- new `tests/hub/ui/test_pr_column.py`

## WHAT

```python
pytestmark = pytest.mark.hub_ui_integration
pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

def _pr_row() -> RowView: ...          # make_row(attention=Attention.RED, cells=CellMap({"pr": PrCell(number=518, url=..., flags=(PrFlag("merge conflict", "..."),))}))
def test_pr_column_text_tint_and_open_pr(make_hub_window, tmp_path, monkeypatch) -> None: ...
```

## HOW

- `monkeypatch.setattr(open_pr.webbrowser, "open", lambda url: True)` as a guard.
- `FakeEngine(snapshots=[make_snapshot(rows=[row])], settings_path=tmp_path / "hub.json")`,
  `window = make_hub_window(engine)`, `engine.emit_next()`, then `qtbot.waitUntil`
  for the model to hold the row (as existing UI tests do).
- Column index from `sorted(COLUMNS, key=lambda c: c.order)` (id `"pr"`).

## ALGORITHM

```
index = window.model.index(0, col["pr"])        # make_snapshot: each row is a top-level node
assert window.model.data(index, DisplayRole) == "#518 · merge conflict"
assert window.model.data(index, BackgroundRole) == ATTENTION_COLOURS[Attention.RED]
menu = window.row_menu(window.model.index(0, 0)); assert "Open PR" in [a.text() for a in menu.actions()]
window._on_double_click(index); assert window.engine.runner.calls[-1][0] == "open_pr"
```

## DATA

- No new fixtures; uses `FakeEngine`, `make_row`, `make_snapshot` from
  `tests/hub/conftest.py`.
