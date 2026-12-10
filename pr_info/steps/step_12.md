# Step 12 — `test_scale.py` rework: new-object snapshots, view attached

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_12.md`). Steps 2–11 are done. Implement only this step (tests only, no production code; if a bound fails, follow the Tests section: write `pr_info/.blocked.txt` and stop). Run the checks, then commit once.

## WHERE

- Modify: `tests/hub/ui/test_scale.py`

## WHAT

```python
def _rebuilt(snapshot: HubSnapshot, changed: set[IssueKey]) -> HubSnapshot
    """New RowView objects for every row (as build_snapshot produces); ``next_action`` changed and re-rendered on ``changed``."""

def _view(model: HubTreeModel) -> QTreeView   # attached, resized, shown offscreen

def test_model_update_with_view_10k_rows_under_bound(qtbot) -> None
def test_unchanged_snapshot_with_view_10k_rows_under_bound(qtbot) -> None
def test_footer_only_snapshot_10k_rows_under_bound(qtbot) -> None
```

`_registries()` already passes `actions` (step 3). Replace `_with_next_action` (it kept unchanged rows as the same objects — an identity fast path production never hit before reuse) with `_rebuilt`.

## HOW

- Production path: follow-up snapshot = `reuse_previous(snapshot, _rebuilt(snapshot, changed))`, as the engine does.
- Time `model.apply_snapshot(...)` plus `QApplication.processEvents()` (relayout and paint of the attached `QTreeView`) together.
- Unchanged case: `reuse_previous(snapshot, _rebuilt(snapshot, set()))` → `groups is` previous → apply is near-free; assert `groups is` and the bound.
- Footer-only case: `dataclasses.replace(snapshot, taken_at=...)` → bound.
- Keep the existing sort test (with the view attached) and `_timing_checked()` (bounds only in serial runs).

## ALGORITHM

```text
_rebuilt: new = {r.key: render_row(replace(r, next_action="changed"), COLUMNS) if r.key in changed else replace(r)
                 for r in rows}
          # render_row (hub/core/render.py) recomputes `render` for changed rows, as build_snapshot would;
          # unchanged rows keep equal render values; render_row (no actions) keeps each row's inline_action
          rebuild scope_rows, rows, groups (row + children) from new
```

## DATA

10 × 1,000 rows (unchanged). Two bounds, one per thread:

```python
BUILD_BOUND_SECONDS = 2.0
"""Bound for build_snapshot: it runs on the hub-publish worker, not the UI thread."""
UI_BOUND_SECONDS = 1.0
"""Bound for each UI-thread phase (model apply + relayout, sort)."""
```

Replace `BOUND_SECONDS` with these two: `test_publish_10k_rows_under_bound` and `test_publish_10k_rows_with_column_filter_under_bound` use `BUILD_BOUND_SECONDS`; every model/view test uses `UI_BOUND_SECONDS`. Mention the split in the module docstring. (Measured serially with new render values: build 1.32–1.45 s, model/view phases under 1.0 s.)

## Tests

This step is the test. If a bound fails in a serial run (`extra_args=["-n", "0", "-p", "no:cacheprovider", "tests/hub/ui/test_scale.py"]`), write one line to `pr_info/.blocked.txt` naming the test and the measured time, and stop.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` with `extra_args=["-n", "0", "tests/hub/ui/test_scale.py"]`; full unit suite. Commit: `test(hub): scale test with new-object snapshots and an attached view (#1662)`.
