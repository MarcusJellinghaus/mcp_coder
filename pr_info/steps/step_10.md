# Step 10 — Docs: R-53, data-model §4.14, data inventory

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 10** from `pr_info/steps/step_10.md`: bring the hub docs in line with the new dependency chart. Docs only. One commit.

## WHERE

- `docs/hub/requirements.md` (R-53, line ~110)
- `docs/hub/data-model.md` (§4.14, line ~485)
- `docs/hub/data-inventory/work-groups.md` (the "dependency chart" row)

## WHAT

**R-53** (`requirements.md`):

- Rows in the main view's default order and nesting. A member not shown in the main view sits under its sub-issue parent. A column sort clicked in the main view is not followed.
- A Status column, identical to the main view's.
- Bar fill = state: in progress blue, waiting grey striped, error / needs action red, needs attention yellow, done pale green, other neutral grey. Precedence done > red > yellow > waiting > in progress > other. A short reason in the bar where it fits.
- Critical path = thick double outline (dark inside, orange outside), bold bar text (the row label stays normal), `◆`. The cycle outline is purple.
- Show done (default on): closed sub-issues of open epics, greyed with `✓`, in a Done lane. The epic row shows `(d/t)`.
- The dialog opens at its content size, clamped to the screen; nothing is remembered.
- Requests: when the chart opens, per open epic of the group 1 issue fetch + at least 1 sub-issue page (30 sub-issues per page); none while the rate limit pauses polls. No Jenkins request. Recomputing per snapshot makes no request.

**§4.14** (`data-model.md`):

- `items` order: the main view's order (the group's `GROUPER` node built from `snapshot.rows`, before the lifts, flattened pre-order). Members not shown in the main view go after their `nest_group` parent's subtree. Done items go after their epic's open subtree, ordered by number. Spans still come from `nest_group`.
- `ChartItem`:
  - `status`: the main view's Status text (`04:plan-review`, `?`, ignore-status label name)
  - new fields `status_chip`, `state`, `reason`, `progress`, `done`
- `chart_payload(..., titles=None)` and `DONE_TITLES` (process lifetime, filled by the chart action).
- `members` excludes done items.
- In the §4.14 intro (line ~487), replace "never part of `HubSnapshot` and never cached" with "never part of `HubSnapshot`; the payload is never cached, but the titles of closed sub-issues live in the process-lifetime map `DONE_TITLES` (filled by the chart action, read by `chart_payload`)".

**`work-groups.md`**: the dependency chart row.

- Sources: `LinkIndex` + issues + `scope_rows` / `rows` of the current snapshot, plus on-demand sub-issue titles.
- Storage: replace "memory, never cached" with "payload in memory, never cached; closed sub-issue titles in the process-lifetime map `DONE_TITLES`".
- Requests: replace "0 requests" with "per chart open: per open epic of the group 1 issue fetch + at least 1 sub-issue page (30 per page; none while paused); per delivered snapshot: 0 requests".

## HOW

Edit the existing sentences in place. Keep each doc's style (one bullet per requirement in R-53, field lists in §4.14).

## Tests

None (docs only).
