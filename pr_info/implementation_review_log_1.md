# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

`src/mcp_coder/hub/core/links.py:255` — medium — `next_in_epic` also takes ready children that are epics themselves (`is_parent`), but `next_to_pick` leaves them out. A sub-epic with no status label therefore gets rank 4 and the "next in epic" why-line, yet it is greyed in Next tasks in groups. That breaks plan decision 2 ("`next_in_epic` is a subset of `next_to_pick`") and the acceptance rule that a next-in-epic issue stands out. Fix: filter on `pickable - is_parent` here.
`docs/hub/data-inventory/work-groups.md:20` — low — Step 11 did not update the `next_in_epic` and `next_to_pick` rows. They still say "not an epic header" and leave out "not label-held" and `is_parent`, so they disagree with the data-model.md §4.9 text changed in this diff.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/links.py around line 255, restrict next_in_epic candidates to `pickable - is_parent` so that sub-epic children (is_parent) are excluded, making next_in_epic a strict subset of next_to_pick; add a unit test with an epic whose ready child is itself an epic (no status label) asserting it is not in next_in_epic and gets no rank-4 / 'next in epic' why-line.
- In docs/hub/data-inventory/work-groups.md around line 20, update the next_in_epic and next_to_pick rows to match data-model.md §4.9: state the not-label-held condition and the is_parent exclusion instead of 'not an epic header'.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
