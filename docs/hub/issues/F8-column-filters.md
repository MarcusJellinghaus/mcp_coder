<!--
title: Hub: Excel-like filter per column header
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: F8
depends_on: [H1b]
blocks: []
-->

**Blocked by** {{H1b}} (and {{H1a}} through it). Part of epic {{EPIC}} (step F8).

## Purpose

The Show bot / human / unassigned checkboxes (H1a, H1b) are coarse. After this issue each column header has a filter button, like Excel's AutoFilter: pick the values to show (e.g. only two repos, or only failure statuses), see which columns are filtered, clear them in one click.

## Scope

- **Header** `hub/ui/filter_header.py`: `FilterHeaderView(QHeaderView)` paints a small filter icon in each section whose `ColumnSpec.filter_values` is set (H1a); highlighted when the column is filtered. Click on the icon (not the label, which keeps sorting) opens the popup. Installed on the tree through H1b's `UI_EXTENSIONS` (one line); no edit to `main_window.py`.
- **Popup** `hub/ui/filter_popup.py`: search box, "(Select all)", one checkbox per distinct value with its count, OK / Cancel / Clear. Values come from `ColumnSpec.filter_values(row)` over `HubSnapshot.scope_rows` (the view mode's rows before the filter stage, so excluded values stay listed; several values per row allowed, e.g. PR flags).
- **Predicate and filter stage**: H1a's core (`hub/core/filters.py`) already has `row_passes(row, column_filters, columns)` and applies it in the filter stage, which drops non-matching rows: filters hide, only the view mode greys (D-04). A filtered work-group member is absent; a group with no passing member disappears. A filter stores the *excluded* values per column, so values that appear later are shown by default. F8 adds only the UI that edits `column_filters` (through the engine's `set_filters`, which re-runs the filter stage without a poll) and the distinct-value listing for the popup (pure, `hub/core/filters.py`). F8 touches neither the grouper, the proxy, nor F5's code.
- **Persistence**: H1a's `hub.json` key `column_filters` (`{column_id: [excluded values]}`); "Clear all filters" as an H1a `MENU_ENTRIES` entry (View menu) and in the footer (segment "3 filters active", H1a footer registry) when any is set.
- Columns added by F2 / F3 / F5 get filters by setting `filter_values` in their own `ColumnSpec`; no change here.

## Requirements covered

- R-108 — per-column Excel-like filters with a custom header.
- R-14 — filters remembered between runs (column part).

## Out of scope

Show bot / human / unassigned and view modes (H1a, F5); free-text search across all columns.

## Acceptance criteria

- [ ] Every column with `filter_values` shows a filter icon; clicking the header label still sorts.
- [ ] The popup lists the distinct values with counts, searches, selects all / none, and applies on OK.
- [ ] Filtered columns are visibly marked; the footer shows the count; Clear all filters resets them.
- [ ] Filters persist in `hub.json`; a value first seen after the filter was set is shown.
- [ ] A filtered row is hidden, never greyed; the popup still lists its value (from `scope_rows`).
- [ ] Unit tests for the distinct-value listing and the `set_filters` → filter stage path (`row_passes` itself is H1a's); a `hub_ui_integration` test sets a filter through the popup and checks the visible rows.

## Decisions

- Applied: D-04 (filters hide, only the view mode greys), D-14 (`hub.json`).
- To settle in analysis: filter icon painting vs. a button widget per section. Excluded values are stored (H1a's filter stage).

## Dependencies / references

- Read first: docs/hub/requirements.md (R-14, R-108), docs/hub/architecture.md (§3 extension points: column specs, footer).
- Epic {{EPIC}}; depends on {{H1b}} (header, `UI_EXTENSIONS`) and {{H1a}} (filter stage).
