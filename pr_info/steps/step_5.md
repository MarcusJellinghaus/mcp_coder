# Step 5 — Footer segment `filters_active`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly.
> Write the tests first, then the code. Run format, pylint, mypy and the fast pytest
> set; everything must pass. One commit.

## WHERE

- New: `src/mcp_coder/hub/core/footer/filters.py`
- `src/mcp_coder/hub/core/footer/__init__.py` — append to `SEGMENTS`
- `docs/hub/data-inventory/snapshot-footer.md` — `filters_active` row
- New test: `tests/hub/core/footer/test_filters.py`
- `tests/hub/core/footer/test_basic.py` — `test_segments_registered_in_order`

## WHAT

```python
"""Footer segment: the number of active column filters."""

def render_filters_active(snapshot: HubSnapshot) -> FooterItem | None:
    """Return "N filters active" with the filtered column ids as tooltip; None without filters."""

FILTERS_ACTIVE_SEGMENT = FooterSegment("filters_active", 60, render_filters_active)
```

## HOW

- Imports only `..model` and `.base` — never `..columns` (cycles through `publish`), hence
  column ids, not headers, in the tooltip.
- `SEGMENTS`: append `FILTERS_ACTIVE_SEGMENT` at the end (render order comes from `order`).
- Count only, no click handler.

## ALGORITHM

```
ids = sorted(snapshot.column_filters)
if not ids: return None
n = len(ids)
text = f"{n} filter{'s' if n != 1 else ''} active"
return FooterItem(text, "Filtered columns: " + ", ".join(ids))
```

## DATA

`FooterItem(text="2 filters active", tooltip="Filtered columns: pr, repo")`, attention `NONE`.

## Docs (`docs/hub/data-inventory/snapshot-footer.md`)

Update the `filters_active` row: source `HubSnapshot.column_filters` (data-model §4.11);
UI text "N filters active", count only, no click; tooltip lists the filtered column ids;
missing → done in F8; drop "not in data-model.md §4.11".

## Tests first

`tests/hub/core/footer/test_filters.py` (use `make_snapshot(column_filters=...)`):

- No filters → `None`.
- One filter → `"1 filter active"`; two → `"2 filters active"`, tooltip lists both ids sorted.

`tests/hub/core/footer/test_basic.py::test_segments_registered_in_order`: add
`FILTERS_ACTIVE_SEGMENT` to the expected list and `"filters_active"` to the id list (import
from `mcp_coder.hub.core.footer.filters`).
