# Step 7 — `merged: N` footer segment

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` only (steps 1–6 are done: `is_kept_merged` exists in `rows/merged.py`).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/footer/basic.py`
- `src/mcp_coder/hub/core/footer/__init__.py` (`SEGMENTS`)
- `tests/hub/core/footer/test_basic.py`

## WHAT

```python
def render_kept_merged(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the number of rows kept because they were merged during this run.

    Returns:
        ``merged: N`` with a tooltip naming View → Clear merged rows; ``None``
        when no scope row is kept.
    """

KEPT_MERGED_SEGMENT = FooterSegment("kept_merged", 32, render_kept_merged, "left")
```

## HOW

- Import `is_kept_merged` from `..rows.merged`.
- Register `KEPT_MERGED_SEGMENT` in `SEGMENTS` right after `RATE_LIMIT_SEGMENT` (left zone: 10, 20, 25, 30, **32**; the centre zone starts at 35).
- Count `snapshot.scope_rows`, not `snapshot.rows`: rows hidden by the Show toggles still count, so you can see there is something to clear.
- Extend the module docstring by one sentence.

## ALGORITHM

```
n = sum(1 for row in snapshot.scope_rows if is_kept_merged(row))
if n == 0: return None
return FooterItem(f"merged: {n}", "Issues merged during this hub run — View → Clear merged rows removes them")
```

## DATA

A `FooterItem` with `attention=Attention.NONE`. `id` and `zone` are set by `publish._with_footer`.

## Tests (write first)

- Two kept scope rows and one active row → text `merged: 2`.
- No kept rows → `None`.
- A kept row filtered out of `rows` but present in `scope_rows` is counted.
- A row with `("active", "kept_merged")` is not counted.
- Update `test_segments_registered_in_order`, and check that the segment orders stay distinct.
