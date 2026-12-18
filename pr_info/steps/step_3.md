# Step 3 — Turn column

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_3.md`) only. Write the tests first, then the code. One
commit.

## WHERE
- `src/mcp_coder/hub/core/columns/turn.py` (new)
- `src/mcp_coder/hub/core/columns/__init__.py` — insert `TURN_COLUMN` between
  `SESSION_COLUMN` and `NEXT_ACTION_COLUMN`
- `tests/hub/core/columns/test_turn.py` (new)
- `tests/hub/core/columns/test_basic.py` (`test_registry_lists_columns_by_order`:
  add `"turn"` after `"session"`)
- `tests/hub/core/columns/test_filter_values.py` (`test_filterable_columns`:
  add `"turn"`)

## WHAT
```python
TURN_ORDER: tuple[str, ...] = (TURN_ME, TURN_OTHERS, TURN_BOT_WAIT, TURN_BOT, TURN_HOLD, TURN_DONE)
"""Sort order of the Turn glyphs; rows without a turn sort last."""

TURN_MEANINGS: dict[str, str] = {
    TURN_ME: "your turn: a human step assigned to you or to nobody",
    TURN_OTHERS: "someone else's turn: a human step assigned to others only",
    TURN_BOT_WAIT: "waiting for the bot to pick it up",
    TURN_BOT: "the bot is working on it",
    TURN_HOLD: "on hold: ignore label or open blocker",
    TURN_DONE: "nothing to do: waiting for merge, merged or cleaned up automatically",
}
"""Meaning of each glyph: the column tooltip and the legend text."""

def turn_text(row: RowView) -> str: ...        # glyph or ""
def _turn_sort(row: RowView) -> int: ...       # index in TURN_ORDER, len(TURN_ORDER) when empty
def _turn_tip(row: RowView) -> str | None: ... # TURN_MEANINGS.get(glyph)

TURN_COLUMN = ColumnSpec(
    id="turn", header="Turn", order=48, width=50, default_visible=True,
    parts=NEXT_ACTION_PARTS, text=turn_text, sort_key=_turn_sort,
    background=_none, tooltip=_turn_tip,
    filter_values=lambda row: (turn_text(row),),
)
```
Meanings must not contain `—`, `!`, `?`, `✓`, `✗`, `#<digit>` or any Turn
glyph (legend glyph-count tests).

## Tests (`test_turn.py`)
- Spec fields: id, header, order 48, `default_visible`, parts.
- `text` / `tooltip` / `filter_values` for a row with `TURN_CELL` set, and
  for a row without it (`""`, `None`, `("",)`).
- Sorting rows with every glyph and one empty row gives `TURN_ORDER`, then
  the empty row.
- Every meaning is free of the forbidden characters above.
