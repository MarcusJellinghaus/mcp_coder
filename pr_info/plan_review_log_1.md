# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

`pr_info/steps/step_6.md:30` — low — After `_row_data` stops appending `node.summary`, nothing displays the `summary` that `groups.py:86` still computes for issue-headed nodes. `_node_changed` still compares it, and adding that append back later would show the counter twice. Set `summary=None` for head nodes in `groups.py` and adjust `tests/hub/core/test_groups.py`, so that `summary` only ever holds label-only header text, instead of leaving "`groups.py` unchanged".

**Decisions**:

tasks

- Update pr_info/steps/step_6.md (around line 30): replace the 'groups.py unchanged' note with a change that sets summary=None for issue-headed (head) nodes in groups.py (the computation at groups.py:86), so summary only holds label-only header text. Add a matching update to tests/hub/core/test_groups.py asserting head nodes get summary=None and label-only headers keep their summary text.

**Changes**:

applied
applied

## Round 2 — 2026-12-13

**Findings**:

`pr_info/steps/step_6.md:33` — high — Setting `summary=None` on issue-headed nodes in `groups.py` breaks a case the issue requires: label-only headers must keep their counter. `lift_favourites` (`groups.py`) turns an issue-headed node into a label-only header when its head row moves to Favourites. It does this with `dataclasses.replace(node, row=None, …)`, so the header keeps the node's `summary`. With `summary=None` that header shows the epic title with no `(done/total)`. `lift_favourites` has no `LinkIndex`, so it can't recompute the counter. Fix: keep `groups.py` as it is, i.e. drop the round-1 change and its `test_groups.py` edits. `_row_data` dropping the append is enough to prevent a double counter. Also add a test that a favourite epic's remaining label-only header keeps `(d/t)`.

`pr_info/steps/summary.md:30` — high — The architecture table has the same `groups.py sets summary=None on issue-headed nodes` claim, plus the `groups.py` entry in the file lists. Update both with the step 6 fix.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 33), drop the round-1 change: go back to leaving groups.py unchanged (no summary=None on issue-headed nodes) and remove the related tests/hub/core/test_groups.py edits. State that removing the node.summary append from _row_data is what prevents a double counter, and that summary must stay on issue-headed nodes because lift_favourites uses dataclasses.replace(node, row=None, ...) to turn them into label-only headers that still need the (done/total) counter. Add a planned test that when a favourite epic's head row moves to Favourites, the label-only header left behind still shows (d/t).
- In pr_info/steps/summary.md (around line 30), remove the 'groups.py sets summary=None on issue-headed nodes' claim from the architecture table and remove groups.py from the file lists (adding test_groups.py only if step 6 now plans the new favourites-header test there), so it matches the revised step 6.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
