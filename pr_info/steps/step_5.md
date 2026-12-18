# Step 5 — ⏸ leaves the Issue cell; Turn symbols in the legend

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_5.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/hub/core/columns/basic.py`
- `src/mcp_coder/hub/core/legend.py`
- `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/test_legend.py`
- `tests/hub/ui/test_link_cells.py` (`test_link_rect_starts_after_the_hold_markers`)
- `tests/hub/ui/test_legend.py` (only if the glyph-count test needs a change;
  it counts from `SYMBOLS`, so ✓ appearing twice is handled by `Counter`)

## WHAT
`columns/basic.py`:
- Remove `hold_markers`; `ISSUE_COLUMN.text` becomes `lambda row: f"#{row.key[1]}"`
  (drop `_issue_text`).
- `LABEL_MARKER = TURN_HOLD` (imported from `assess.next_action`); it is still
  used by the Issue tooltip hold lines (`_hold_line`), which stay as they are.
  Update its docstring: "Marker of a label hold in the Issue tooltip".

`legend.py` `SYMBOLS`:
- Remove the `LABEL_MARKER` / `ISSUE_COLUMN` entry.
- After the two `SESSION_COLUMN` entries and before the `NEXT_ACTION_COLUMN`
  entries, add one entry per glyph in `TURN_ORDER`:
  `SymbolEntry(glyph, TURN_COLUMN, TURN_MEANINGS[glyph])`.

## Tests
- `test_basic.py`: a row held by a label shows `#1` in the Issue cell; the
  Issue tooltip still lists `⏸ label "wait"`. Drop or rewrite the
  `hold_markers` assertions.
- `tests/hub/core/test_legend.py` `CASES`: remove the Issue ⏸ case; add six
  Turn cases after the Session cases, each produced by `TURN_COLUMN.text` of a
  row assessed with `CONTRIBUTORS` (reuse `next_action_rows` constants):
  - 👤 `S04` assigned to me
  - 👥 `S04` assigned to `other`
  - ⏳ `S02` (bot pickup)
  - 🤖 `S03` (bot busy)
  - ⏸ `S04` + `wait`
  - ✓ `S99` (merged)
- `test_link_cells.py`: the hold-marker test no longer applies; replace it
  with a check that a held row's link rect starts at the cell text start, or
  remove it.
