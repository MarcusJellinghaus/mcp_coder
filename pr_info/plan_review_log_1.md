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
