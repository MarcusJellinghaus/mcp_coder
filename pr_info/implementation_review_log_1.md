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

## Round 2 — 2026-12-14

**Findings**:

`src/mcp_coder/hub/core/legend.py:56` — low — The 📌 and ★ meanings repeat the strings "pinned by GitHub label" and "starred on this machine" as literals. Those texts already exist as `LABEL_FAVOURITE_TIP` and `LOCAL_FAVOURITE_TIP` in `hub/core/columns/basic.py`, which this module already imports from. Importing the two constants would give the legend and the Title tooltip one source each, as Decision 6 intends.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/legend.py (around line 56), drop the literal strings "pinned by GitHub label" and "starred on this machine" from the 📌 and ★ meanings. Import `LABEL_FAVOURITE_TIP` and `LOCAL_FAVOURITE_TIP` from `hub/core/columns/basic.py` and use them, so the legend and the Title tooltip share one source (Decision 6).

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
