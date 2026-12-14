# Step 6 — Docs

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`:
document the readable tree and the `collapsed` key. Docs only, one commit.

## WHERE / WHAT
- `docs/hub/data-model.md` §4.12 table — new row after `table`, `window`:
  `collapsed` | sorted `list` of `[repo, number]`: tree nodes the user
  collapsed; key = top-level header issue, else the node key (sentinels for
  Pinned & starred, Label: X, PR group); validated on load; an issue entry is
  pruned when its repo has scope rows, is fetched and error-free and the issue
  is closed or missing; cleared by Reset layout | hub UI (#1854) | absent = none
  collapsed | R-10.
- `docs/hub/data-inventory/hub-memory-and-settings.md` — matching row after
  `hub.json` `window`, same columns as its neighbours: written by
  `HubMainWindow.save_table` (debounced, `notify=False`), read by
  `TreeExpansion` (`hub/ui/expansion.py`), re-applied on every model
  `layoutChanged`.
- `docs/hub/requirements.md` R-10 — after "The tree's expand arrows and
  indentation sit in the Title column.": indentation 16 px per level scaled with
  the zoom; ▸/▾ triangles sized to the font on every node with children;
  every parent node starts expanded (including the PR group); nodes the user
  collapses stay collapsed across refreshes and restarts until expanded or
  View → Reset layout. Add: this replaces #1818 Decision 12 ("new inner nodes
  start collapsed … nothing persists").
- `docs/hub/data-inventory/work-groups.md` Label: X groups row (line 31) —
  replace "expanded on appearance" with: expanded by default like every parent
  node; a group the user collapsed stays collapsed when it reappears (R-10).

Write only facts the code now holds; no history beyond the #1818 note.
