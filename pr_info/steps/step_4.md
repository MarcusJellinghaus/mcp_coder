# Step 4 — Row action `DEPENDENCY_CHART`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only. It uses
`chart_payload` (step 3). Write the tests first. One commit.

## WHERE

- New `src/mcp_coder/hub/core/actions/dependency_chart.py`
- `src/mcp_coder/hub/core/actions/__init__.py` (append after `HISTORY`)
- New `tests/hub/core/actions/test_dependency_chart.py`
- `tests/hub/core/actions/test_issue_history.py`, `tests/hub/core/actions/test_kept_merged.py`:
  replace `ACTIONS[-1] is HISTORY` with `ACTIONS[-2] is HISTORY` (or an index check); the label-list
  tests there use an empty `LinkIndex`, so the new entry does not show and they stay unchanged.

## WHAT

```python
def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Issue row whose work group has a ranked member (so ≥ 2 ranked members)."""

def _chart(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the row's dependency chart from the snapshot; no GitHub or Jenkins request."""

DEPENDENCY_CHART = Action(
    id="dependency_chart",
    label="Dependency chart",
    order=140,
    scope="row",
    applies=_applies,
    run=_chart,
    busy_label=None,
)
```

## HOW

- `_applies`: `row is None or row.kind != "issue"` → `False`; `group = links.components.get(row.key)`;
  `group is not None and any(links.components.get(k) == group for k in links.work_order)`.
  One pass over `work_order`; `build_work_order` ranks only groups with ≥ 2 nodes, so one ranked member
  is enough. Works for parent rows (no `work_order` entry of their own).
- `_chart`: no row → `ActionResult(ok=False, message="issue not listed")`;
  `payload = chart_payload(ctx.snapshot, (row.key,), load_label_catalogue())`;
  `None` → `ActionResult(ok=False, message="no dependency chain in this group")`;
  else `ActionResult(ok=True, payload=payload)`.
- `ACTIONS`: append `DEPENDENCY_CHART` after `HISTORY` (menus follow list order).

## DATA

`ActionResult.payload` is a `ChartPayload`.

## Tests (write first)

- `ACTIONS[-1] is DEPENDENCY_CHART`, directly after `HISTORY`; id, label, scope `row`,
  `busy_label is None`, not inline.
- `applies`: `None` row → False; PR row (`kind="pr"`) → False; issue row of a chained group → True;
  the group's parent (epic) row → True; a standalone issue / group with one node → False.
- `run`: returns ok with a `ChartPayload` anchored on the row; no row → not ok; a group that is no
  longer chartable → not ok with the message.
