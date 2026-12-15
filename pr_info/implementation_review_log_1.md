# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/workflows/review/core.py:292` — low — The script calls the reviewer helper `noop_note` directly to build the no-op note text. That skips the step layer: `workflows.md` says scripts call step wrappers, and issue #1888 lists note and comment text as helper work. Have a step build the note, or give it the text, so the script only decides whether the note is set.

**Decisions**:

tasks

- At src/mcp_coder/workflows/review/core.py:292 the script builds the no-op note by calling the reviewer helper `noop_note` directly. Move this through the step layer, as workflows.md requires and as issue #1888 assigns note text to helper work. Either add a step wrapper that builds the note, or have an existing step return the note text. The script should only decide whether the note is set. Update or add tests for the step that now produces the note.

**Changes**:

applied
applied

## Round 2 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
