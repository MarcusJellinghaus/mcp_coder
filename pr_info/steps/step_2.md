# Step 2 — Turn cell set by Next Action (existing texts)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) only. Write the tests first, then the code. One
commit. Do not add branches to `_action` (C901 baseline); only change what
its branches return.

## WHERE
- `src/mcp_coder/hub/core/assess/next_action.py`
- `tests/hub/core/assess/test_next_action_turn.py` (new)

## WHAT
```python
TURN_CELL: CellKey[str] = CellKey("turn")
"""The row's Turn glyph; absent when no turn applies."""

TURN_ME = "👤"        # your turn (assigned to you, or to nobody)
TURN_OTHERS = "👥"    # someone else's turn
TURN_BOT_WAIT = "⏳"  # waiting for the bot
TURN_BOT = "🤖"       # bot working
TURN_HOLD = "⏸"       # on hold
TURN_DONE = "✓"       # nothing to do

Next = tuple[str, str]
"""``(next action text, turn glyph)``; ``""`` = no turn."""
```
Change the return types to `Next` (or `Next | None`): `_session_action`,
`_pr_created_action`, `_merge_failed_action`, `_launch_action`, `_action`.
`_hold_text` and `_your_turn` stay `str`; their callers pair them.

`NextActionContributor.contribute`:
```
if draft.context:
    if draft.held: draft.set_cell(TURN_CELL, TURN_HOLD)
    return
text, turn = _action(...)
draft.next_action = text
if turn: draft.set_cell(TURN_CELL, turn)
```

## DATA — turn of each existing text
| Text | Turn |
|---|---|
| `retrying — see tooltip` | `""` |
| `close the extra sessions`, `close the stray VS Code window`, `continue in VS Code` | 👤 |
| `double-click Session to reopen`, `commit/push or discard changes`, `push or drop local commits/stash`, `remove folder (right-click)` | 👤 |
| `session skipped: …`, `session: …` | 👤 |
| `entry is cleaned up automatically` (replaced in step 9), `folder will be removed` (replaced in step 10) | ✓ |
| `reopens automatically` | ⏳ |
| any `on hold: …` text (session or status branch) | ⏸ |
| `fix status labels` | 👤 |
| `close the epic` | 👤 |
| `—` (`NO_ACTION`) | ✓ |
| `bot will …` | ⏳ |
| `… — Launch bot is off`, `review follow-up needed`, `behind base — update branch`, `ready to merge` | 👤 |
| `waiting for merge`, `merged` | ✓ |
| `bot: … running` | 🤖 |
| `bot: queued` | ⏳ |
| `link a branch`, `your turn: review only (untrusted body)`, `your turn…`, `… — session starts` | 👤 |
| `queued: no free session slot` | ⏳ |
| `assign to a human` | 👤 |
| `waiting for @x` | 👥 |

## Tests (`test_next_action_turn.py`)
Use the helpers of `tests/hub/core/assess/next_action_rows.py` (`_row`,
`_facts`, `_ctx`, `_part`, `_assessment`, `_sessions`, the `S…` labels).
One parametrised case per table row that is reachable with those helpers:
assert `row.cells.get(TURN_CELL)` (`None` for `""`). Plus:
- held context row (`selected_by=("all_open",)`, label `wait`) → ⏸ and
  `next_action == ""`;
- unheld context row → no `TURN_CELL`.

Existing next-action tests must stay green unchanged.
