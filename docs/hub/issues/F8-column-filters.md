<!--
title: Hub: Excel-like filter per column header
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement]
step: F8
depends_on: [H1]
blocks: []
-->

**Blocked by** {{H1}}. Part of epic {{EPIC}} (step F8).

## Purpose

The Show bot / human / unassigned checkboxes (H1) are coarse. After this issue each column header has a filter button, like Excel's AutoFilter: pick the values to show (e.g. only two repos, or only failure statuses), see which columns are filtered, clear them in one click.

## Scope

- **Header** `hub/ui/filter_header.py`: `FilterHeaderView(QHeaderView)` paints a small filter icon in each section whose `ColumnSpec.filter_values` is set (H1); highlighted when the column is filtered. Click on the icon (not the label, which keeps sorting) opens the popup.
- **Popup** `hub/ui/filter_popup.py`: search box, "(Select all)", one checkbox per distinct value of the current rows with its count, OK / Cancel / Clear. Values come from `ColumnSpec.filter_values(row)` (several values per row allowed, e.g. PR flags).
- **Predicate** `hub/ui/columns/filtering.py` (Qt-free, unit-tested): `row_passes(row, column_filters, columns) -> bool`. A filter stores the *excluded* values per column, so values that appear later are shown by default.
- **Proxy**: H1's `QSortFilterProxyModel` over its one-level tree model combines H1's `visible_rows` filters and `row_passes`, marking rows `filtered` rather than dropping them. Whatever grouper is registered (H1's flat one, later F5's work groups) reads that flag; how filtered members of a group show follows D-04 (decided in F5). F8 touches neither the grouper nor F5's code.
- **Persistence**: `hub.json` key `column_filters` (`{column_id: [excluded values]}`); "Clear all filters" in the View menu and in the footer (segment "3 filters active", H1 footer registry) when any is set.
- Columns added by F2 / F3 / F5 get filters by setting `filter_values` in their own `ColumnSpec`; no change here.

## Requirements covered

- R-108 — per-column Excel-like filters with a custom header.
- R-14 — filters remembered between runs (column part).

## Out of scope

Show bot / human / unassigned (H1); how a filter hides members of a work group (D-04, F5); free-text search across all columns.

## Acceptance criteria

- [ ] Every column with `filter_values` shows a filter icon; clicking the header label still sorts.
- [ ] The popup lists the distinct values with counts, searches, selects all / none, and applies on OK.
- [ ] Filtered columns are visibly marked; the footer shows the count; Clear all filters resets them.
- [ ] Filters persist in `hub.json`; a value first seen after the filter was set is shown.
- [ ] Unit tests for `row_passes`; a `hub_ui_integration` test sets a filter through the popup and checks the visible rows.

## Decisions

- Applied: D-14 (`hub.json`).
- Open, settled in F5: D-04 (filtered members of a work group).
- To settle in analysis: store excluded vs. included values (excluded recommended); filter icon painting vs. a button widget per section.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-14, R-108), docs/hub/architecture.md (§3 extension points: column specs, footer).
- Epic {{EPIC}}; depends on {{H1}}.
