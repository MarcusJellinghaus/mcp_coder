# Step 2 — Status-10 Next Action and Launch-bot-dependent attention

## LLM prompt

> Read `pr_info/steps/summary.md` (design changes 2 and 3, Decisions) and this
> file. Step 1 is done (`PrCell.escalation_target`, `bot_on`,
> `mergeable_state` exist). Implement step 2 only, test first, then make all
> project checks pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/assess/attention.py`
- `tests/hub/core/assess/test_next_action_status.py`
- `tests/hub/core/assess/test_attention.py`
- `tests/hub/test_real_data_probe.py` (`ALLOWED_NEXT_ACTIONS["awaiting_merge"]`)
- Docs: `docs/hub/data-model.md` (`next_action` order list),
  `docs/hub/data-inventory/row-view.md` (`next_action` row),
  `docs/hub/data-inventory/session.md` (line about `waiting for merge`),
  `docs/hub/requirements.md` R-45 (yellow only while Launch bot is on; off → red)

## WHAT

`next_action.py`:

```python
PR_CREATED_ID = "pr_created"
REVIEW_FOLLOW_UP = "review follow-up needed"
BOT_OFF_SUFFIX = " — Launch bot is off"
_BOT_FIX = {"merge_conflict": "resolve merge conflict", "failing_ci": "fix failing CI"}

def _label_name(ctx: AssessContext, internal_id: str) -> str: ...
def _waiting_why(cell: PrCell | None) -> str: ...
def _pr_created_action(cell: PrCell | None, ctx: AssessContext, draft: RowDraft) -> str: ...
```

`attention.py`: `_pr_rules(..., bot_on: bool, ...)` — new parameter; the
contributor reads `bot_on` from the row's `PR_CELL` (`draft.cells`; absent →
`False`).

## HOW

- In `_action`, insert right after the `if draft.held:` block:
  `if status is not None and status.internal_id == PR_CREATED_ID: return _pr_created_action(cell, ctx, draft)`
  where `cell = draft.cells.get(PR_CELL.name)` if it is a `PrCell`
  (import `PR_CELL`, `PrCell` from `.pr_cell`). The session branches above it
  stay first, so a live session keeps its text; held rows keep `on hold: …`.
- `_label_name`: first `StatusInfo.name` in `ctx.labels.statuses.values()` with
  that `internal_id`; fall back to the id.
- `_waiting_why` (from the cell only): no cell or `number is None` →
  `"no open PR"`; flag `"CI running"` → `"CI running"`; `mergeable_state ==
  "unknown"` → `"GitHub is still computing mergeability"`; `draft` →
  `"PR is a draft"`; else `f"PR not merge-ready (mergeable state: {state or 'unknown'})"`.
- `attention.py`, the existing yellow rule (`is_10 and not held and automated`):
  `bot_on` → unchanged yellow text "… — the coordinator escalates it
  automatically"; not `bot_on` → `Attention.RED`, `f"{prefix}{problems} — Launch bot is off"`.
  The review rule (red, "not yet escalated") is unchanged.

## ALGORITHM

```
target = cell.escalation_target if cell else None
if target in _BOT_FIX:
    if cell.bot_on: return f"bot will {_BOT_FIX[target]}"
    why += f"{LAUNCH_BOT_OFF} — the scheduled job may escalate to {_label_name(target)}"
    return _BOT_FIX[target] + BOT_OFF_SUFFIX
if target: return REVIEW_FOLLOW_UP
if cell and cell.merge_ready: return "ready to merge"
why += _waiting_why(cell); return "waiting for merge"
```

## DATA

Next Action texts: `bot will resolve merge conflict`, `bot will fix failing CI`,
`resolve merge conflict — Launch bot is off`, `fix failing CI — Launch bot is off`,
`review follow-up needed`, `ready to merge`, `waiting for merge`.

## Tests (write first)

`test_next_action_status.py` (helpers in `next_action_rows.py`; add a PR fact or
a `FnContributor` that sets `PR_CELL` as needed):
- conflict, bot on → `bot will resolve merge conflict`, attention YELLOW;
- conflict, bot off → `resolve merge conflict — Launch bot is off`, RED, a why-line
  starting with `LAUNCH_BOT_OFF` and naming `status-71:merge-conflict`;
- failing CI on/off → the CI texts, naming `status-81:failing-ci` when off;
- review feedback, bot on and off → `review follow-up needed`, RED;
- merge-ready → `ready to merge`;
- CI running / unknown / no PR → `waiting for merge` with the matching why-line;
- held status-10 with conflict → `on hold: …`;
- status-10 with one live session → the session text;
- other statuses unchanged (existing tests). Replace
  `test_waiting_for_merge_of_another_users_status_10` accordingly.

`test_attention.py`: existing yellow cases run with Launch bot on; add bot-off
cases → RED "… — Launch bot is off" and no yellow reason.

`test_real_data_probe.py`: allow the new prefixes for `awaiting_merge`:
`"waiting for merge"`, `"ready to merge"`, `"bot will"`,
`"resolve merge conflict"`, `"fix failing CI"`, `"review follow-up needed"`.
