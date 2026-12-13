# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

src/mcp_coder/hub/core/actions/extra_labels.py:44 — low — The "non-status labels of an issue" filter (`status_labels` set, then drop those names) is written out again here and in `assess/status.py:84-88`. Put it in one shared helper so the checklist and the `LABELS` cell can't drift apart.
src/mcp_coder/hub/core/rows/extra_labels.py:72 — low — The selector also matches `status-*` labels, but `lift_label_groups` only looks at the `LABELS` cell, which leaves status labels out. A status label added to `view.extra_labels` by hand therefore adds dimmed context rows that never get a "Label: X" group and end up scattered through the normal groups. Skipping status labels in the selector would keep it in line with the cell and the checklist.

**Decisions**:

tasks

- Extract the 'non-status labels of an issue' filter (build the status_labels set, then drop those names) into one shared helper. Use it in both src/mcp_coder/hub/core/actions/extra_labels.py:44 and src/mcp_coder/hub/core/assess/status.py:84-88 so the checklist and the LABELS cell share one definition. Update or add unit tests for the helper.
- Make the extra-labels selector in src/mcp_coder/hub/core/rows/extra_labels.py:72 skip status-* labels, using the same shared non-status helper. A status label added to view.extra_labels by hand should then add no context rows, which keeps the selector consistent with the LABELS cell and lift_label_groups. Add a unit test where view.extra_labels contains a status label and check that no extra rows are selected for it.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
