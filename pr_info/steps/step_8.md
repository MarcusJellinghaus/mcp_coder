# Step 8 — Filter header repaints only on filter changes (rule U5)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`). Implement only this step with TDD: tests first, then code. Run the checks, then commit once.

## WHERE

- Modify: `src/mcp_coder/hub/ui/filter_header.py` (`install` → inner `on_snapshot`)
- Tests: `tests/hub/ui/test_filter_header.py`

## WHAT / HOW

```python
def on_snapshot(snapshot: HubSnapshot) -> None:
    active = set(snapshot.column_filters)
    if active == style.active:
        return
    style.active = active
    header.viewport().update()
```

## ALGORITHM

See above: compare the filtered column ids with the painted set; repaint only on a difference.

## DATA

Unchanged (`FilterHeaderStyle.active`).

## Tests (write first)

In `tests/hub/ui/test_filter_header.py`: emit two snapshots with the same `column_filters` → the header viewport's `update` is called once (patch `header.viewport().update` with a counter, or count paint events); a snapshot with another filtered column → called again and `style.active` updated.

## Checks

Format, mypy, ruff; `markers=["hub_ui_integration"]` on `tests/hub/ui/test_filter_header.py tests/hub/ui/test_filter_popup.py`; full unit suite. Commit: `perf(hub/ui): repaint the filter header only on filter changes (#1662)`.
