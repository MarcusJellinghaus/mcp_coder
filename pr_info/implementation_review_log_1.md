# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`tests/hub/core/test_legend.py:9` — low — The core test imports the private `_session_text` and the private test helpers `_facts` / `_row` from `next_action_rows`. It could build the Session cases with `SESSION_COLUMN.text(row)` on a row that has a session cell, which tests the cell the user sees and drops the private import.

**Decisions**:

tasks

- In tests/hub/core/test_legend.py, stop importing the private `_session_text` and the `_facts` / `_row` helpers from `next_action_rows`. Build the Session legend cases from rows that have a session cell, assert on `SESSION_COLUMN.text(row)` (the cell the user sees), and remove the private imports.

**Changes**:

applied
applied
