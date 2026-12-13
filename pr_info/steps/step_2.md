# Step 2 — Next Action `behind base — update branch` for status-10 issue rows

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step** (`pr_info/steps/step_2.md`)
> only. Follow TDD: add the tests to `tests/hub/core/assess/test_next_action_status.py`
> first, then change `_pr_created_action` in
> `src/mcp_coder/hub/core/assess/next_action.py`. Keep the change to one new branch; do not
> touch `pr_next_action` in `src/mcp_coder/hub/core/pr_rows.py`. Run the project's checks
> and produce one commit.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py` (modify `_pr_created_action` and the
  module docstring)
- `tests/hub/core/assess/test_next_action_status.py` (add one parametrized test)
- `tests/hub/test_real_data_probe.py` (add `"behind base"` to
  `ALLOWED_NEXT_ACTIONS["awaiting_merge"]`)

## WHAT

`_pr_created_action(cell: PrCell | None, checked: bool, ctx: AssessContext, draft: RowDraft) -> str`
— signature unchanged; one new branch. The text is written inline (like `"ready to merge"`),
no new constant.

Module docstring, `status-10` bullet: add `behind base — update branch` (red) between
`review follow-up needed` and `ready to merge`.

## HOW

- Placement inside `_pr_created_action`: after `if target: return REVIEW_FOLLOW_UP` and
  before `if cell is not None and cell.merge_ready`.
  - Escalation targets (conflict, failing CI, review) still win — when the bot has
    something to fix, Hand to bot is the action (decision 1).
  - Behind wins over `waiting for merge` with why-line `CI running` (decision 11).
  - Hold text and a live session text still win: `_action` returns them before
    `_pr_created_action` is called (decision 10).
- `draft.raise_attention(Attention.RED, ...)` — `Attention` is already imported.

## ALGORITHM

```
... existing escalation-target branches ...
if target: return REVIEW_FOLLOW_UP
if cell is not None and cell.number is not None and cell.mergeable_state == "behind":
    draft.raise_attention(Attention.RED, f"PR #{cell.number}: behind base")
    return "behind base — update branch"
if cell is not None and cell.merge_ready: return "ready to merge"
... unchanged ...
```

## DATA

- Next Action text: `behind base — update branch`
- Attention: `Attention.RED`, reason `PR #<number>: behind base`
- No new why-line.

## Tests (written first)

In `tests/hub/core/assess/test_next_action_status.py`, next to the other status-10 tests,
using the existing `_row`, `_facts`, `_ctx`, `PR_GREEN`, `S10`, `BOT_ON` helpers:

```python
BEHIND = replace(PR_GREEN, mergeable_state="behind")
```

One parametrized test over:
1. `BEHIND` → `"behind base — update branch"`, `Attention.RED`,
   `"PR #518: behind base" in row.attention_reasons`.
2. `replace(BEHIND, ci_status="in_progress", ci_conclusion=None)` → the behind text, red.
3. `replace(BEHIND, ci_conclusion="failure")` with `_ctx(settings=BOT_ON)` →
   `"bot will fix failing CI"` (escalation wins).

No extra held / live-session tests: the existing
`test_held_status_10_with_conflict_keeps_hold_text` and
`test_status_10_with_one_live_session_keeps_session_text` cover that precedence.

In `tests/hub/test_real_data_probe.py`, add `"behind base"` to the
`"awaiting_merge"` tuple of `ALLOWED_NEXT_ACTIONS` (opt-in probe; not run by the unit suite).

## Commit

`feat(hub): Next Action "behind base — update branch" for status-10 rows`
