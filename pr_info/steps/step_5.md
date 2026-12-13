# Step 5 — Docs and legend text

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`)
of issue #1818. Bring the hub docs and the remaining docstrings / legend text in line
with the nested tree built in steps 2–4. Keep each edit to the sentences that are now
wrong. One commit.

## WHERE / WHAT

- `docs/hub/requirements.md`
  - R-12: tree by work group; inside a group each issue under its sub-issue parent, any
    depth; blocked-by never nests; a parent that is not a row shows as `#N <title>`.
  - R-14: a sort sorts each level; a subtree moves with its parent; a parent sorts by
    the extreme over itself and its subtree.
  - R-23: inside groups the default order is startable first (work-order position);
    priority orders the groups and the rows without a position.
  - R-53: "Rows in sub-issue order" — same parent choice as the tree (`nest_group`).
- `docs/hub/open-decisions.md` D-12: inside groups replaced by the work-order rule (#1818).
- `docs/hub/data-model.md`
  - §4.9 `rank`: no longer "unaffected by the position in `LinkIndex.work_order`" for
    the order inside groups; `header` / `progress` rows: label-only nodes at any depth.
  - §4.11 `groups`: recursive `GroupNode`; attention over all non-context descendant rows.
- `docs/hub/data-inventory/work-groups.md`: `members` row "tree children" → nested by
  sub-issue parent.
- `docs/hub/architecture.md` Grouping hook row: "one-level tree" → tree nested by
  sub-issue inside each work group; lifts keep the subtree.
- `src/mcp_coder/hub/ui/legend.py` `TASKS_TEXT`: "(d/t) after a parent's title" (covers
  label-only nodes too); update `tests/hub/ui/test_legend.py` only if it pins the text.
- `src/mcp_coder/hub/core/assess/epic.py`: adjust the module docstring if it describes
  `GroupNode.summary` as flat / group-header only.
- Grep `docs/hub` and `src/mcp_coder/hub` for "one level", "one-level", "top-level
  node" and `↳`; fix remaining stale mentions.

## Tests

No new tests; the existing suite must pass.

## DATA

None.
