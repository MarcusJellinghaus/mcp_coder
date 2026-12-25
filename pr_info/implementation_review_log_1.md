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
