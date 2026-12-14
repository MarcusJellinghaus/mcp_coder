# Step 4 — History action on the long-running pool

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
> Write the test first, then the one-line change. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/actions/issue_history.py`
- `tests/hub/core/actions/test_issue_history.py`

## WHAT

`HISTORY = Action(..., long_running=True)` — no other field changes.

## HOW

`Action.long_running` already exists (`hub/core/actions/base.py`); the engine sends
`long_running` actions to the long-running pool (`engine_actions.py`). No engine change.

## ALGORITHM

None.

## DATA

None.

## Tests (write first)

In `test_history_is_registered_before_dependency_chart`, add
`assert HISTORY.long_running is True`.
