# Step 6 — Held marker in the Issue cell

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`), then issue #1576 (Contributors → `hold.py` → "Held marker").
> Implement test-first in `tests/hub/core/columns/test_basic.py`, see the test fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): held marker in the Issue cell`.

## WHERE

- `src/mcp_coder/hub/core/columns/basic.py`
- `tests/hub/core/columns/test_basic.py`

## WHAT

```python
HELD_MARKER = "⏸ "

def _issue_text(row: RowView) -> str:
    """Return ``#<number>``, prefixed with the held marker for a held row."""
    return f"{HELD_MARKER if row.held else ''}#{row.key[1]}"
```

## HOW

- The sort key stays `row.key`, so the marker does not change the sort.
- The tooltip stays the URL.
- Nothing else renders `RowView.held`.

## Tests

Parametrised: `make_row(held=False)` → `"#1"`; `make_row(held=True, hold_reasons=(HoldReason("wait"),))` → `"⏸ #1"`. The sort key is unchanged in both cases.
