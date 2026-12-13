# Step 8 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_8.md`) only: document
the dependency chart in the hub docs. Match the existing style of each file (terse, one requirement per
bullet, tables unchanged in shape). No code changes. One commit.

## WHERE

- `docs/hub/requirements.md`
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/work-groups.md`

## WHAT

1. `requirements.md`, section "Actions":
   - R-50: add "dependency chart" to the action list (after "history").
   - New **R-53** after R-52: Dependency chart (right-click an issue row whose work group has at least
     two ranked members): a non-modal window per work group from the current snapshot only; rows in
     sub-issue order with parents as summary bars; one column per step (1 issue = 1 step; issues
     without open blockers among the group's ranked issues at step 1, each blocked issue one step after
     its latest blocker; outside, count-only and parent blockers add no step); an arrow per
     blocker → blocked link, dashed at parents; critical path strong, slack light, slack 0 off a
     critical path neutral; cycles (also through parents) marked and listed, not drawn; links at a
     parent without a bar listed as text; outside blockers listed; legend; light
     and dark theme; follows the hub zoom and new snapshots ("group no longer open" note when the group
     is gone); double-click opens the issue.
2. `data-model.md`: new **§4.14 Dependency chart (`ChartPayload`)** after §4.13: computed on demand by
   `chart_payload(snapshot, anchors, catalogue)` (`hub/core/dependency_chart.py`), never part of
   `HubSnapshot`, never cached; `rank_work` forward (path, critical path, cycles, blocks count) and on
   the reversed edges (`path` = step) over `work_graph`'s nodes and edges; slack = top − (step + path −
   1); fields of `ChartItem` / `ChartEdge` / `ChartPayload` in one short list; refresh = recompute per
   delivered snapshot on the UI thread: the first open anchor decides, and its group dropping below two
   ranked nodes ends the refresh.
3. `work-groups.md`: one table row `dependency chart` (field = `ChartPayload`; derived on demand from
   `LinkIndex` + issues; produced by `chart_payload`; used by the chart window; status "exists as-is";
   relevance "useful"; note: shares `work_graph` with `build_work_order` and `nest_group` with #1818).
   Update the summary counts line accordingly.

## HOW / ALGORITHM / DATA

Documentation only; no code.
