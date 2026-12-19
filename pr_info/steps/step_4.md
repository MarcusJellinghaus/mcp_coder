# Step 4 — Native-blocker exemption for `status-11` / `status-11i`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

An issue with an open native "blocked by" link can still be analysed. The shared helper
`ignore_reasons` stops reporting `BLOCKED_BY_DEPENDENCY` for issues at
`status-11:issue-analysis-bot` or `status-11i:issue-analysing`, so the coordinator, the hub
(hold, Turn column, pickup warning), `mcp-coder watch` and `issue-stats` agree. Ignore labels
(`blocked`, `wait`, `Epic`) still count. Approval afterwards still goes to `01b` (unchanged).

## WHERE

- `src/mcp_coder/workflow_utils/issue_helpers.py`
- Tests: `tests/workflow_utils/test_issue_helpers.py`

## WHAT

```python
from mcp_coder.config.workflow_mapping import BUSY_OF_STEP, DISPATCH_OF_STEP

_BLOCKER_EXEMPT: frozenset[str] = frozenset(
    {DISPATCH_OF_STEP["analyse-issue"], BUSY_OF_STEP["analyse-issue"]}
)
"""Statuses whose issues are processed despite an open native blocker."""

def ignore_reasons(label_names, blocked, ignore_labels) -> list[str]:  # signature unchanged
```

## ALGORITHM

```
names = list(label_names)            # iterated twice now
ignore = {name.lower() for name in ignore_labels}
reasons = [name for name in names if name.lower() in ignore]
if blocked and not any(name in _BLOCKER_EXEMPT for name in names):
    reasons.append(BLOCKED_BY_DEPENDENCY)
return reasons
```

## HOW

- `ignore_reason` goes through `ignore_reasons`, so it needs no change.
- Direct users of `has_open_blocker` stay unchanged (e.g. `bot_signature`, vscodeclaude
  assessment, `awaiting_blocker`).
- Update the docstrings of `ignore_reasons` / `ignore_reason` and the module docstring: the
  analyse-issue statuses are exempt from the blocker reason.

## Tests (write first)

In `test_issue_helpers.py`:
- `ignore_reasons(["status-11:issue-analysis-bot"], True, [])` → `[]`; same for
  `status-11i:issue-analysing`.
- `ignore_reasons(["status-11q:issue-your-turn"], True, [])` → `[BLOCKED_BY_DEPENDENCY]`.
- `ignore_reasons(["status-11:issue-analysis-bot", "Wait"], True, ["wait"])` → `["Wait"]`.
- `ignore_reason` on an issue at `status-11` with `blocked_by_open=1` → `None`.
- A generator `label_names` (not a list) still works.

Run the tests of the callers too (`tests/hub/core/assess/`, `tests/jenkins_tools/`,
`tests/workflows/coordinator/`); none should need changes.

## DATA

Unchanged signatures and return types.
