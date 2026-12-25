# review-implementation review log 1

## Round 1 — 2026-12-25

**Findings**:

`src/mcp_coder/hub/core/links.py:356` — low — `parent_of` repeats the pass `_children` already makes (`links.py:91`): both loop over every cached issue and call `_parent_key`. Build `parent_of` once and pass it into `_children`, so each issue's parent is resolved once, in one place.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/links.py, resolve each cached issue's parent once: build the `parent_of` mapping (currently built around line 356) a single time, pass it into `_children` (around line 91), and have `_children` derive the child lists from it instead of looping over every cached issue and calling `_parent_key` again. Leave behaviour unchanged and keep the existing LinkIndex tests passing.

**Changes**:

applied
applied

## Round 2 — 2026-12-25

**Findings**:

`src/mcp_coder/hub/core/links.py:284` — low — `resolve` walks each closed issue's whole closed-parent chain again with no memo, so a chain of k closed issues costs O(k²). The issue asks for one pass and says review must check it. Fix: cache each resolved ancestor's group so every issue is walked only once.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/links.py, add memoisation to `resolve` (around line 284): store the resolved work group for each closed issue as it is computed, and on later lookups stop the closed-parent chain walk at the first ancestor already in that cache. Each issue should be walked once (one pass overall, as the issue requires) and the resulting `closed_groups` must stay the same. Add a unit test with a chain of several closed issues, checking that every issue in the chain maps to the correct group.

**Changes**:

applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
