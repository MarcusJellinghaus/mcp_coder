# Summary — #1821 Dependency chart window

Right-click an issue row → **Dependency chart**: a non-modal, custom-painted window showing the row's
work group as a Gantt-style chart. Rows follow the sub-issue structure (parents as summary rows); each
issue's bar sits at its *step* (earliest start); arrows run from every blocker to every issue it blocks;
the critical path, slack and cycles are coloured and explained in a legend. The window is computed from
the current snapshot only (no GitHub / Jenkins request) and follows new snapshots, the hub zoom and the
light / dark theme.

## Architectural / design changes

- **Shared work graph (core).** The node / edge / extra-blocked building inside `build_work_order`
  moves to `work_graph(members, links, issues)` in `hub/core/links_work_order.py`. `build_work_order`
  and the chart payload both use it, so the chart ranks exactly what the Order column ranks
  (Decision 6). `WorkOrder` is not extended.
- **Nesting helper (core, new `hub/core/nesting.py`).** `nest_group(members, links, issues)` orders a
  work group by sub-issue structure with #1818's rules (work-order position per level, parent ranked by
  its best descendant, `parent` field wins for a child with two parents, loop guard). Reads `LinkIndex`,
  not `GroupNode`; #1818 reuses it (Decision 7).
- **Chart payload (core, new `hub/core/dependency_chart.py`).** Frozen dataclasses (`ChartItem`,
  `ChartEdge`, `ChartPayload`) and one function `chart_payload(snapshot, anchors, catalogue)`:
  `rank_work` forward (path, critical path, cycles, blocks count) and on the reversed edges (`path` used
  as `step`, Decision 5); slack, summary spans, dashed parent edges, cycle lines (loops through
  parents included), unplaced-edge lines, outside-blocker lines.
  The first open anchor (closed anchors skipped) decides the group, which also re-finds it after a
  snapshot change (Decision 13) — no separate re-find function. That group having fewer than two
  ranked nodes gives `None` ("group no longer open"); there is no fall-through to a later anchor.
- **Row action (core, new `hub/core/actions/dependency_chart.py`).** `DEPENDENCY_CHART`, scope `row`,
  `busy_label=None`, appended after `HISTORY` in `ACTIONS`. `applies` is one cheap expression: an issue
  row whose work group has a ranked member (`build_work_order` ranks only groups with ≥ 2 members).
  `run` returns the payload.
- **Pure layout (core, new `hub/core/chart_layout.py`).** Grid geometry from plain numbers (row height,
  step width, label width): label / bar / summary-bar rectangles, elbow arrows (none for cycle edges),
  `item_at` hit-testing, and `colour_role` (Decision 11's colour choice). Used for painting and
  double-click (Decision 14); Qt-free and unit-tested.
- **Window (UI, new `hub/ui/chart_dialog.py`).** `ChartCanvas` (custom `QWidget` in a `QScrollArea`)
  paints labels, bars and arrows from the layout; one rich-text `QLabel` below holds the legend, cycle
  lines, unplaced edges, outside blockers and the "group no longer open" note. Light / dark colour pairs, repaint on
  `PaletteChange`; font follows `ZoomController.changed`. Double-click opens the item's url with
  `QDesktopServices`. A `DIALOGS` list (one window per group: an open chart whose members contain the
  clicked key is reused). Registered as `UI_ACTIONS["dependency_chart"]` plus a `UiExtension` whose
  `install` loads the label catalogue once, binds it with `functools.partial` and forwards
  `bridge.snapshot_ready` to every open chart (no module-level catalogue).
- **Refresh never goes through the engine.** A chart recomputes `chart_payload` on the UI thread per
  snapshot (≤ 8 ms) and repaints only when the frozen payload differs. Re-running the action per
  snapshot would loop: every action's finish publishes a snapshot.
- **Refs without the registry.** The snapshot carries no `RepoRegistry`: refs use `short_ref` relative to
  the group key's repo, and the nesting helper matches a child's `parent` field by case-insensitive repo
  name and number.

## Definitions used throughout

- **Members**: every key `k` with `links.components[k] == group`. **Nodes**: the non-parent members
  (`work_graph`). A group is chartable when it has ≥ 2 nodes.
- **step** = `int(path)` of `rank_work` on the reversed edges; **path** = `int(path)` of the forward call;
  **top** = `max(step + path - 1)` over the nodes; **slack** = `top - (step + path - 1)`.
- **Colour role** (`colour_role`, `chart_layout.py`): `summary` for a parent; for a node `critical`
  (`on_critical_path`), else `slack` (slack > 0), else `neutral`.
- **Dashed edge**: blocker or blocked is a parent. **Cycle edge**: an in-group edge, solid or dashed,
  `(a, b)` where `a` is reachable from `b` over in-group edges (or `a == b`); not drawn, listed as text;
  steps still follow `rank_work` (loops through parents do not change them).
- **Unplaced edge**: a drawn edge with an end that has no bar (a parent without a span); no arrow,
  listed as `#a blocks #b` in the notes (`ChartPayload.unplaced`).

## Files

Created:

- `src/mcp_coder/hub/core/nesting.py`
- `src/mcp_coder/hub/core/dependency_chart.py`
- `src/mcp_coder/hub/core/actions/dependency_chart.py`
- `src/mcp_coder/hub/core/chart_layout.py`
- `src/mcp_coder/hub/ui/chart_dialog.py`
- `tests/hub/core/test_nesting.py`
- `tests/hub/core/test_dependency_chart.py`
- `tests/hub/core/actions/test_dependency_chart.py`
- `tests/hub/core/test_chart_layout.py`
- `tests/hub/ui/test_chart_dialog.py`

Modified:

- `src/mcp_coder/hub/core/links_work_order.py` (extract `work_graph`)
- `src/mcp_coder/hub/core/actions/__init__.py` (register `DEPENDENCY_CHART`)
- `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS`, `UI_EXTENSIONS`)
- `tests/hub/core/test_links_work_order.py` (helper test)
- `tests/hub/core/actions/test_issue_history.py`, `tests/hub/core/actions/test_kept_merged.py`
  (`ACTIONS[-1] is HISTORY` no longer holds)
- `docs/hub/requirements.md` (new R-53, R-50 action list)
- `docs/hub/data-model.md` (new §4.14 next to §4.13)
- `docs/hub/data-inventory/work-groups.md` (payload row)

## Steps

1. `work_graph` extracted from `build_work_order`.
2. Nesting helper `nest_group`.
3. Chart payload `chart_payload`.
4. Row action `DEPENDENCY_CHART`.
5. Pure layout `layout_chart` / `item_at` / `colour_role`.
6. Chart window: `ChartCanvas`, `ChartDialog`, `notes_html`, colours, zoom, double-click.
7. Chart handler `open_dependency_chart`, `DIALOGS` reuse, snapshot refresh, `install` and registration.
8. Docs.
