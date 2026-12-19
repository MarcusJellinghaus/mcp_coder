# Step 2 — Hub rules for `status-11q:issue-your-turn`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 (the labels) is done. Add `ISSUE_YOUR_TURN_ID`, the helper
> `only_blocker_holds`, and the `11q` cases in `next_action`, `priority` and
> `unowned`, tests first. Update the hub docs. One commit; all checks pass.
> Do not touch `vscodeclaude/status.py` (step 3).

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py`
- `src/mcp_coder/hub/core/assess/hold.py`
- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/assess/priority.py`
- `src/mcp_coder/hub/core/assess/unowned.py`
- Tests: `tests/hub/core/assess/next_action_rows.py`,
  `test_next_action_status.py`, `test_next_action_turn.py`, `test_priority.py`,
  `test_unowned.py`, `test_hold.py`; `tests/hub/test_real_data_probe.py`
- Docs: `docs/hub/data-model.md`, `docs/hub/data-inventory/row-view.md`,
  `docs/hub/requirements.md` (R-03)

## WHAT

```python
# workflows/vscodeclaude/types.py
ISSUE_YOUR_TURN_ID = "issue_your_turn"
"""``internal_id`` of ``status-11q``: handed back to the author; no session starts."""

# hub/core/assess/hold.py
def only_blocker_holds(reasons: Sequence[HoldReason]) -> bool:
    """Return whether every hold reason is an open blocker; true for no reasons."""
    return all(isinstance(reason, BlockerHold) for reason in reasons)

# hub/core/assess/next_action.py
ANSWER_OR_APPROVE = "your turn: answer or approve"
"""Next action of a ``status-11q`` row assigned to me or nobody."""

def _waiting_for(facts: RowFacts) -> str:
    """Return ``waiting for @a, @b`` from the issue's assignees."""

def _issue_your_turn_action(facts: RowFacts, draft: RowDraft) -> Next | None:
    """Return the text and turn of a ``status-11q`` row not held, or held only by blockers.

    Returns:
        ``None`` for any other status or hold, so ``_action`` falls through.
    """

# hub/core/assess/unowned.py
YOUR_TURN_UNOWNED_REASON = "nobody assigned — answer or approve on GitHub"
```

## HOW

- `next_action.py` and `unowned.py` import `ISSUE_YOUR_TURN_ID` from
  `mcp_coder.workflows.vscodeclaude.types` (next_action already imports from
  there) and `only_blocker_holds` from `.hold`.
- `priority.py` imports `ISSUE_YOUR_TURN_ID` the same way.
- `_waiting_for` is the existing tail of `_action` (`"waiting for " + ...`)
  moved into a function; `_action` calls it at the end as before, and
  `_issue_your_turn_action` uses it for the `other` case.
- The `11q` logic lives in `_issue_your_turn_action`, not inline, so the
  complexity-baselined `_action` (`# noqa: C901`, #1893) gains one branch only.
- Update the docstring lists in `next_action.py` (module), `priority.rank_of`
  and `UnownedContributor.contribute` for the new `11q` case.

## ALGORITHM

`next_action._issue_your_turn_action` (modelled on `_merge_failed_action`):
```
status = draft.status
if status is None or status.internal_id != ISSUE_YOUR_TURN_ID:
    return None
if not only_blocker_holds(draft.hold_reasons):
    return None
if draft.assignment == "other":
    return _waiting_for(facts), TURN_OTHERS
return ANSWER_OR_APPROVE, TURN_ME
```

`next_action._action` calls it right after the `_label_problem` check, before
`if draft.held:` — one new branch in `_action`:
```
if (your_turn := _issue_your_turn_action(facts, draft)) is not None:
    return your_turn
```

`priority.rank_of`, rank-1 condition: replace
`status.session_eligible and not draft.held` with
`((status.session_eligible and not draft.held) or status.internal_id == ISSUE_YOUR_TURN_ID)`;
everything else stays (open, not failure, `assignment == "me"`, `no_ignore` —
which already rejects `blocked` / `wait`).

`unowned.contribute`:
```
your_turn = status is not None and status.internal_id == ISSUE_YOUR_TURN_ID
skip if: (not status.session_eligible and not your_turn)
         or (draft.held and not (your_turn and only_blocker_holds(draft.hold_reasons)))
         ... (all other existing conditions unchanged)
raise YELLOW with YOUR_TURN_UNOWNED_REASON if your_turn else UNOWNED_REASON
```

## Tests first

- `next_action_rows.py`: add `S11Q = "status-11q:issue-your-turn"` and a
  catalogue entry (`internal_id` `issue_your_turn`, `human_action`, no
  `vscodeclaude` commands) to `_catalogue()`. Do not add it to the shared
  `tests/hub/catalogue_config.py` (its label set is pinned in
  `tests/hub/core/test_labels.py`).
- `test_next_action_status.py` / `test_next_action_turn.py`, one parametrised
  table over `(assignees, blocked_by_open, extra label) → (text, turn)`,
  run through the contributor so `_action` and `_issue_your_turn_action` are
  both covered:
  - me → `ANSWER_OR_APPROVE`, 👤
  - nobody → `ANSWER_OR_APPROVE`, 👤
  - other only → `waiting for @x`, 👥
  - me + open blocker (`blocked_by_open=1`, a blocker key in the context) →
    `ANSWER_OR_APPROVE`, 👤
  - `blocked` or `wait` label → `on hold: label …`, ⏸
  - with one live session, the session text still wins.
- `test_priority.py`: `11q` assigned to me → rank 1; with an open blocker →
  rank 1; assigned to nobody / other → not rank 1; with a `wait` label → not
  rank 1. Build a local catalogue that includes `11q` (extend
  `CATALOGUE_CONFIG` as `test_unowned.py` does).
- `test_unowned.py`: add `11q` to its local catalogue; unassigned `11q` →
  yellow with `YOUR_TURN_UNOWNED_REASON`; unassigned + open blocker → same;
  unassigned + `wait` label → no warning; assigned to me → no warning.
- `test_hold.py`: `only_blocker_holds([])` is true, blocker-only true, any
  `LabelHold` false.
- `test_real_data_probe.py` (opt-in): add `"your turn: answer or approve"`,
  `"waiting for @"` and, if missing, `"on hold"` to
  `ALLOWED_NEXT_ACTIONS["awaiting_merge"]`.

## Docs

- `docs/hub/data-model.md`: priority rank 1 and the `unowned` attention row
  mention the `11q` case (rank 1 when assigned to me, also when held only by
  blockers; yellow with its own reason when unassigned).
- `docs/hub/data-inventory/row-view.md`: next-action texts for `11q`.
- `docs/hub/requirements.md` R-03: an unassigned `11q` row is yellow
  (`nobody assigned — answer or approve on GitHub`).

## DATA

`_action` returns `Next = (text, turn)`; no new types. `rank_of` still returns
`(rank, tie-break)`.
