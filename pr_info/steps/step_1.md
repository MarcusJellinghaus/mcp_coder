# Step 1 — Hidden-by-Show count (core helper, snapshot field, footer segment)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 1** from `pr_info/steps/step_1.md`.
> Write the tests first, then the code, and make all checks pass. One commit for this step.

## Goal

Footer item "N rows hidden by Show" when N > 0. N = scope rows failing a Show button
(`_passes` false), whatever the column filters do. One helper computes it; publish stores it on
the snapshot, and diagnostics' `_hidden_rows` reuses it.

## WHERE

- `src/mcp_coder/hub/core/filters.py` — new helper
- `src/mcp_coder/hub/core/model.py` — new `HubSnapshot` field
- `src/mcp_coder/hub/core/publish.py` — set the field in `build_snapshot`
- `src/mcp_coder/hub/core/diagnostics.py` — `_hidden_rows` uses the helper
- `src/mcp_coder/hub/core/footer/filters.py` — new segment
- `src/mcp_coder/hub/core/footer/__init__.py` — register it in `SEGMENTS`
- `docs/hub/data-model.md` — HubSnapshot field table (§4.11) and the footer segment list
- `docs/hub/data-inventory/snapshot-footer.md` — footer zones line + a segment row

## WHAT

```python
# filters.py
def count_hidden_by_show(rows: Iterable[RowView], filters: Filters) -> int:
    """Return how many rows fail a Show button; column filters are not considered."""

# model.py — HubSnapshot, after launch_repos
hidden_by_show: int = 0
"""Scope rows hidden by a Show button (``filters.count_hidden_by_show``); column filters not counted."""

# footer/filters.py
def render_hidden_by_show(snapshot: HubSnapshot) -> FooterItem | None: ...
HIDDEN_BY_SHOW_SEGMENT = FooterSegment("hidden_by_show", 61, render_hidden_by_show, "right")
```

## HOW

- `publish.py`: add `count_hidden_by_show` to the existing `from .filters import (...)` list.
  The name must be looked up in `publish`'s namespace so the test can patch it. In
  `build_snapshot`, after `filters = Filters.from_settings(settings)`, pass
  `hidden_by_show=count_hidden_by_show(scope_rows, filters)` to the `HubSnapshot(...)` call.
  `footer_snapshot` and `reuse_previous` use `dataclasses.replace`, so they keep the value
  without changes.
- `diagnostics._hidden_rows`: `show = count_hidden_by_show(snapshot.scope_rows, filters)`;
  the column-filter count still loops, counting only rows that pass Show. The existing
  rule "a row failing both counts under `show` only" stays.
- `footer/__init__.py`: import `HIDDEN_BY_SHOW_SEGMENT` and append it to `SEGMENTS`, after
  `FILTERS_ACTIVE_SEGMENT`. Update the module docstring of `footer/filters.py` to name both
  segments.
- Docs:
  - Add a `hidden_by_show` row to the HubSnapshot table in `docs/hub/data-model.md`.
  - Add `hidden_by_show` 61 to the right zone in the footer segment list.
  - In `snapshot-footer.md`, add it to the footer-zones line and add a segment row like the
    `filters_active` one.

## ALGORITHM

```
count_hidden_by_show(rows, filters):
    return sum(1 for row in rows if not _passes(row, filters))

render_hidden_by_show(snapshot):
    n = snapshot.hidden_by_show
    if n <= 0: return None
    return FooterItem(f"{n} row{'s' if n != 1 else ''} hidden by Show",
                      "Rows hidden by the Show buttons (Bot, Human, Unassigned); column filters not counted")
```

## DATA

- `HubSnapshot.hidden_by_show: int` (default `0`).
- `FooterItem(text="2 rows hidden by Show", tooltip=…, attention=Attention.NONE)`;
  "1 row hidden by Show" for one row.

## Tests (write first)

- `tests/hub/core/test_filters.py`:
  - `count_hidden_by_show` counts rows hidden by Human off, and by Unassigned off past
    status-01. A red unassigned row and a `category=None` row are not counted.
  - A favourite counts with `show_favourites=False` and does not with `True`.
- `tests/hub/core/test_publish_column_filters.py` (use `_publish`):
  - Monkeypatch `mcp_coder.hub.core.publish.count_hidden_by_show` with a spy that records its
    arguments and returns `7`.
  - Publish with `{"column_filters": {"repo": ["b"]}, "filters": {"show_human": False}}`.
  - Assert `snapshot.hidden_by_show == 7`.
  - Assert the spy got all scope rows (both keys, so the column filter did not narrow them)
    and `Filters(show_human=False)`.
  - Without the patch, the default publish gives `hidden_by_show == 0`. These fixture rows
    have no category, so Show never hides them.
- `tests/hub/core/footer/test_filters.py`: `None` at 0, singular at 1, plural at 2
  (`make_snapshot(hidden_by_show=…)`).
- `tests/hub/core/test_diagnostics.py::test_build_hidden_rows` must still pass unchanged.
