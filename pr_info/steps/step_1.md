# Step 1 — One-line log dock rows, full text in the tooltip

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) for
> issue #1855. TDD: first add the test below to `tests/hub/ui/test_log_view.py` and check that it
> fails, then change `LogListModel.data` in `src/mcp_coder/hub/ui/log_view.py`, then update the
> log dock bullet in `docs/hub/architecture.md`. Keep `setUniformItemSizes(True)`, `format_line`,
> `copy_selection` and `_matches` unchanged. Run the project's checks; this is one commit.

## WHERE

- `tests/hub/ui/test_log_view.py` — new test (the module is already marked `hub_ui_integration`).
- `src/mcp_coder/hub/ui/log_view.py` — `LogListModel.data`, the `DisplayRole` and `ToolTipRole` branches.
- `docs/hub/architecture.md` — the **Ring buffer** bullet that describes F6's log dock.

## WHAT

No new functions or signatures. Only the body of the existing method changes:

```python
def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
    """Return the line's first text line, its level colour or its full text."""
```

New test:

```python
def test_multi_line_last_row_keeps_single_line_height(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None: ...
```

## HOW

- The test reuses the existing helpers and fixtures: `_record`, `_feed`, `_buffer`, `log_dock`
  and `log_engine`. It shows the window and the dock as `test_auto_scroll_unless_scrolled_up`
  does (`window.show()`, `window.docks["log"].show()`, `qtbot.waitExposed(window)`), so the view
  lays out its items.
- No new imports in `log_view.py`.

## ALGORITHM

`data()`, `DisplayRole`:
```
first, *rest = format_line(line).splitlines()
return f"{first} (+{len(rest)} lines)" if rest else first
```

`data()`, `ToolTipRole`:
```
if len(line.message.splitlines()) <= 1 and not line.exc_text: return None
text = line.message
if line.exc_text: text += "\n" + line.exc_text
return text
```

Test:
```
show window + log dock; wait until exposed
_feed(buffer, 3); waitUntil rowCount == 3; height = view.visualRect(index(0)).height()
buffer.handle(_record(msg="UI stalled\nsample 1\nsample 2"))   # becomes the LAST row
waitUntil rowCount == 4
assert visualRect(index(0)).height() == height and visualRect(index(3)).height() == height
assert DisplayRole of row 3 ends with "UI stalled (+2 lines)"; ToolTipRole of row 3 == the full message
```

## DATA

- `DisplayRole` → `str`: one line, e.g. `"12:00:01 INFO mcp_coder.test: UI stalled (+2 lines)"`.
  A single-line record gives exactly `format_line(line)`, as today.
- `ToolTipRole` → `str | None`: the full message, plus `"\n" + exc_text` when set. `None` for a
  single-line message without `exc_text`.
  - The existing `test_colours_and_tooltip` stays valid: row 0 → `None`, and row 3's tooltip
    (`"failed\n" + traceback`) still contains `ValueError`.

## Docs

In the **Ring buffer** bullet of `docs/hub/architecture.md`, add one sentence after the part
about filtering and copying: a multi-line record shows its first line plus ` (+N lines)` (all
rows stay one line high), its tooltip shows the full text, and copy and filter use the full text.

## Done when

- The new test passes. Before the fix it fails, because every row takes the height of the
  multi-line last row.
- The existing tests in `tests/hub/ui/test_log_view.py` pass.
- The architecture doc sentence is in place.
