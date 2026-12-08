# Step 6 — UI: filter popup

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` exactly.
> First run the precondition check. Write the tests first, then the code. Run format,
> pylint, mypy, the fast pytest set and the `hub_ui_integration` set for
> `tests/hub/ui/test_filter_popup.py`; everything must pass. One commit.

## Precondition

`mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "0", "tests/hub/ui/test_qt_smoke.py"], markers=["hub_ui_integration"])`
must report 1 passed. If it fails or skips (Qt missing): write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/hub/ui/filter_popup.py`
- New test: `tests/hub/ui/test_filter_popup.py` (`pytestmark = pytest.mark.hub_ui_integration`,
  `pytest.importorskip("pytestqt")`, `pytest.importorskip("PySide6.QtWidgets")`, Qt imports
  inside tests — same header as `tests/hub/ui/test_favourites.py`)

## WHAT

```python
BLANKS = "(Blanks)"
VALUE_ROLE: int = Qt.ItemDataRole.UserRole + 1

class FilterPopup(QFrame):
    """Excel-like value filter of one column: search, (Select all), values, OK / Cancel / Clear."""

    def __init__(
        self,
        counts: Mapping[str, int],
        excluded: AbstractSet[str],
        on_apply: Callable[[tuple[str, ...]], None],
        parent: QWidget | None = None,
    ) -> None: ...
    # public children for tests: search (QLineEdit), select_all (QCheckBox),
    # values (QListWidget), buttons (QDialogButtonBox), clear_button (QPushButton)

def show_filter_popup(
    window: HubMainWindow, engine: HubEngineLike, spec: ColumnSpec, pos: QPoint
) -> FilterPopup:
    """Open the popup of ``spec`` at global ``pos`` over the window's current snapshot."""
```

## HOW

- `FilterPopup`: `setWindowFlags(Qt.WindowType.Popup)`,
  `setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)`; `QVBoxLayout` of `QLineEdit`
  (placeholder "Search"), `QCheckBox("(Select all)")` with `setTristate(True)`,
  `QListWidget`, `QDialogButtonBox(Ok | Cancel)` plus
  `addButton("Clear", ButtonRole.ResetRole)`.
- Items: label `f"{BLANKS if value == '' else value} ({count})"`, `VALUE_ROLE` = value,
  flag `ItemIsUserCheckable`, checked unless value in `excluded`. Order: values sorted
  case-insensitively, `""` last.
- Signals: `search.textChanged` → `_on_search`; `select_all.clicked` → `_on_select_all`;
  `values.itemChanged` → `_sync_select_all`; OK → `_on_ok`; Cancel → `close`;
  Clear → `on_apply(())` then `close`.
- `show_filter_popup`: `snapshot = window.model.snapshot` (may be `None` → no rows, no
  filters); `counts = distinct_values(snapshot.scope_rows, spec)`;
  `current = dict(snapshot.column_filters)`; `on_apply` builds the full mapping and calls
  `engine.set_column_filters`; `popup = FilterPopup(counts, set(current.get(spec.id, ())), on_apply, parent=window)`
  (the `Qt.WindowType.Popup` flag keeps it a separate popup window; the parent keeps it
  alive — without a parent or a live Python reference PySide deletes it as soon as it is
  shown); `popup.move(pos)`, `popup.show()`.
  Import `HubMainWindow` only under `TYPE_CHECKING`.

## ALGORITHM

```
_on_search(text): for item: item.setHidden(text.casefold() not in item.text().casefold()); _sync_select_all()
_on_select_all(): visible = [i for i in items if not i.isHidden()]
                  target = Unchecked if all checked(visible) else Checked
                  set target on visible (block itemChanged), _sync_select_all()
_sync_select_all(): visible states → all Checked: Checked; none: Unchecked; else PartiallyChecked
_on_ok(): unchecked = {value of unchecked items}
          kept = excluded - set(counts)          # excluded values not listed right now stay excluded
          on_apply(tuple(sorted(unchecked | kept))); close()
on_apply (show_filter_popup): mapping = {k: v for k, v in current.items() if k != spec.id}
          if excluded: mapping[spec.id] = excluded;  engine.set_column_filters(mapping)
```

## DATA

- `on_apply` receives the excluded values of this column (`()` = no filter).
- `engine.set_column_filters` receives every current registered filter, this column replaced.

## Tests first (`tests/hub/ui/test_filter_popup.py`, use `qtbot`)

- Lists values with counts, "(Blanks)" for `""` and last; previously excluded values unchecked.
- Search hides non-matching items; "(Select all)" with an active search unchecks / checks only
  the visible items; tri-state shows `PartiallyChecked` for a mixed visible set.
- OK calls `on_apply` with the unchecked values (sorted); an excluded value missing from
  `counts` stays in the result.
- Cancel closes without calling `on_apply`; Clear calls `on_apply(())`.
- `show_filter_popup` with `make_hub_window()` over a `FakeEngine` whose snapshot (emitted
  via `engine.emit_next()` + `qtbot.waitUntil`) has `scope_rows` in repos `a`, `b` and
  `column_filters={"pr": ("merged",)}`: the popup's parent is the window
  (`window.findChild(FilterPopup)` returns it, visible, with the `Popup` window flag);
  counts come from `scope_rows`; unchecking `b` + OK records
  `{"pr": ["merged"], "repo": ["b"]}` in `engine.column_filters_set`.
- `show_filter_popup` before any snapshot (`model.snapshot is None`) opens with an empty list.
