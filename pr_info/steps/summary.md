# Summary — #1921 Dependency chart: Status column, state colours, ◆ critical path, Show done, fit to screen, main-view order

Part of epic #1918. Mock-up: https://claude.ai/artifact/GnCwd9tymXKbNSRZzasLCL

## Goal

The dependency chart (#1821) should read like the main view:

- **Status column** with the same text and chip as the main view's Status column.
- **Bar fill shows the issue's state** (in progress, waiting, error, needs attention, done, other). The critical path is shown by a double outline, bold bar text and `◆` (the row label stays normal).
- **Show done**: closed sub-issues of the group's open epics appear greyed, with `✓`, in a Done lane. Their titles are fetched when the chart opens.
- **The dialog opens at the size of its content**, clamped to the screen.
- **Rows follow the main view's default order and nesting.**

## Design decisions (KISS)

| Topic | Decision |
|---|---|
| Row order | Run the existing `GROUPER.group(...)` (`hub/core/groups.py`) on only this group's issue rows from `snapshot.rows`, in their existing order. That yields exactly one node: the group's main-view node before `lift_favourites` / `lift_label_groups`, so starred, pinned and label-group rows keep their place. Flatten it pre-order. A label-only node stands for its issue (the top node stands for `links.headers[group]`). Members not shown in the main view are inserted after their `nest_group` parent's subtree; members without a parent go after the header's subtree at depth 1, as the main view places top-level members under the header row (the header is placed first if the walk didn't place it); without a header they go at the end, depth 0. So a member's depth is the same whether or not it is shown. **`groups.py` is not changed.** With no rows shown (most existing tests), the result is `nest_group` order with the header's subtree first. |
| One helper, used twice | `_insert_after_subtree(order, parent, key)` places both members that aren't shown and done rows. |
| Status | `row.render["status"]` (text + chip) of the member's issue row in `snapshot.scope_rows` (`kind == "issue"`). Without a row: catalogue fallback (ignore_status label, the single known status label, `?` for unknown / 2+, else `""` — or `—` if #1919 has landed, matching `columns/basic.py`). No pending label in the fallback. |
| State | One classifier over a few inputs (attention, status info, held, has assignee), filled from the `RowView` when there is one, otherwise from the issue and the catalogue. Precedence: done > red > yellow > waiting > in progress > other. |
| Reason in the bar | Only three cases: red / yellow → the row's first attention reason (e.g. `CI failing`); waiting on an open blocker → `waiting for #N`; human step assigned to me → `your turn`. Otherwise `""`. |
| Done rows | Closed children (`links.epics[epic]`) of open epics in the group whose `sub_issues` is not `None`, placed after the epic's subtree and ordered by number. `done=True`, no steps, slack or critical path. Not in `ChartPayload.members`. |
| Done titles | The cached issue's title, else the process-lifetime map `DONE_TITLES` in `hub/core/dependency_chart.py`, else `""` (shown as `#N`). The chart action fills the map with one `IssueManager.list_sub_issues` call per open epic (1 issue fetch + at least 1 sub-issue page each), on the action pool, and makes none while `snapshot.paused_until` is set. The worker merges with one `dict.update`; readers only call `.get` (no lock). |
| Show done | The dialog keeps the full payload. With Show done off, the canvas gets a copy without done items. The layout adds a Done lane only when the payload has done items, so off also hides the lane. |
| Colours | `colour_role(item)` = `"summary"` for parents, else `item.state`. The critical path is a separate outline drawn from `item.on_critical_path`, with bold text inside the bar (`bar_font`); the row label is not bold. The cycle outline moves from orange to purple. |
| Size | Fitted once after the zoom is applied: content size by hand, clamped to `default_geometry(self).size()` (`hub/ui/layout.py`). No refit, no persistence. |
| No file split | `dependency_chart.py` and `chart_dialog.py` stay below the 750-line limit. |

## Architectural / design changes

- `ChartItem` gets new fields with defaults (existing constructions keep working):
  - `status_chip: str | None`
  - `state: ChartState`
  - `reason: str`
  - `progress: str`
  - `done: bool`

  `status` now uses the main view's format (`04:plan-review`, not `04: plan-review`).
- `ChartPayload.items` follows the main view's order and nesting, not `nest_group`. Summary spans still come from `nest_group`.
- `chart_payload(snapshot, anchors, catalogue, titles=None)` takes a new optional title map.
- New module-level map `DONE_TITLES: dict[IssueKey, str]` in `hub/core/dependency_chart.py`.
- The chart action now makes GitHub requests when the chart opens: per open epic, 1 issue fetch + at least 1 sub-issue page (30 per page; the repo lookup is cached). This reverses R-53's "no GitHub request" for this one fetch.
- Layout:
  - `ChartMetrics.status_width` (default `0.0`)
  - `ItemBox.status` cell
  - `ChartLayout.done_header` (Done lane, `None` without done items)
  - step columns start after label + status + Done lane
- `colour_role` returns state roles. `COLOURS` gets state roles in light / dark pairs; `critical` / `slack` / `neutral` are dropped, and the critical-path outline colours are added.
- `ChartDialog` gets a **Show done** checkbox and fit-to-content sizing.
- `hub/core` stays Qt-free; `◆` and `✓` are text glyphs (no emoji).

## Files

Modified:

- `src/mcp_coder/hub/core/dependency_chart.py`: order, status, state, done rows, `DONE_TITLES`
- `src/mcp_coder/hub/core/actions/dependency_chart.py`: fetching the done titles
- `src/mcp_coder/hub/core/chart_layout.py`: Status column, Done lane, `colour_role`
- `src/mcp_coder/hub/ui/chart_dialog.py`: painting, colours, legend, Show done, sizing
- `tests/hub/core/test_dependency_chart.py`
- `tests/hub/core/actions/test_dependency_chart.py`
- `tests/hub/core/test_chart_layout.py`
- `tests/hub/ui/test_chart_dialog.py`
- `docs/hub/requirements.md` (R-53)
- `docs/hub/data-model.md` (§4.14)
- `docs/hub/data-inventory/work-groups.md`

Created: none. No new modules or folders.

## Steps

1. Main-view row order and depth (core payload).
2. Status cell, state, reason and progress per item (core payload).
3. Done rows and `DONE_TITLES` (core payload).
4. Fetching the done titles in the chart action; the dialog's `on_snapshot` passes `DONE_TITLES`.
5. Layout: Status column and Done lane.
6. Chart dialog: state colours (`colour_role` / `COLOURS`), critical-path outline with bold bar text, legend.
7. Chart dialog: Status cell with chip, `◆` / `✓` glyphs, title elision, tooltips, greyed done rows.
8. Chart dialog: Show done checkbox.
9. Chart dialog: fit to content, clamped to the screen.
10. Docs: R-53, data-model §4.14, data inventory.
