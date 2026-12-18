# Step 8 — Out-of-date active sessions (merged / closed / status moved on)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_8.md`) only. Write the tests first, then the code. One
commit. Put the new branch inside `_session_action`, not `_action`.

## WHERE
- `src/mcp_coder/hub/core/assess/next_action.py`
- `src/mcp_coder/hub/core/assess/kept_merged.py`
- `src/mcp_coder/hub/core/rows/merged.py`
- Tests: `tests/hub/core/assess/test_next_action_superseded.py` (new),
  `tests/hub/core/assess/test_kept_merged.py`, `tests/hub/core/rows/test_merged.py`,
  `tests/hub/test_real_data_probe.py` (`ALLOWED_NEXT_ACTIONS[KEEP_ACTIVE]`)

## WHAT
```python
# next_action.py
SUPERSEDED_OFF_WHY = "Launch interactive is off — remove the folder by right-click after closing VS Code"

def is_merged_issue(issue: IssueData, memory: RowMemory | None, catalogue: LabelCatalogue) -> bool:
    """Merged: a remembered PR number, or the single status label is ``merged``
    (not counted under an ``ignore_status`` label). State is not checked."""

def _superseded_action(part: SessionPart, cell: SessionCell | None, draft: RowDraft,
                       facts: RowFacts, ctx: AssessContext) -> Next | None:
    """Text of an active session whose issue closed, merged or moved on; else None."""

# _session_action signature: (part, cell, draft, facts, ctx); key = facts.key

# kept_merged.py
def has_active_session(facts: RowFacts) -> bool:
    """Exactly one live (not ``.to_be_deleted``) session, and it is active."""
```
`rows/merged.py` `select_kept_merged` keeps the `state` / `seen_active_open`
checks and replaces its merged test with `is_merged_issue(issue, memory, ctx.labels)`.

## ALGORITHM
```
# _session_action: after the zombie check, before "continue in VS Code"
if a.verdict.active and (text := _superseded_action(...)) is not None: return text

# _superseded_action
st = part.assessment.issue_state
if st.unknown: return None
if not st.is_open: what = "merged" if is_merged_issue(issue, ctx.memory.get(key), ctx.labels) else "closed"
elif st.is_stale or st.is_ineligible: what = "status moved on"
else: return None
if git == "Dirty": tail = "; folder kept (local work)"
elif on and (git == "Clean" or directory_empty): tail = "; folder is then removed"
else: tail = ""; if not on: draft.why.append(SUPERSEDED_OFF_WHY)
return (f"{what} — close VS Code{tail}", TURN_ME)

# KeptMergedContributor.contribute
issue = facts.issue.value
closed_live = (not draft.context and issue is not None
               and issue["state"] == "closed" and has_active_session(facts))
if not (is_kept_closed(draft, facts) or closed_live): return
reset attention, reasons; rank = KEPT_RANK
```

## DATA
`Next = (text, turn)`; turn is always 👤 here.

## Tests
`test_next_action_superseded.py` (active session via `_assessment(active=True, ...)`):
- closed issue + `S99` label, clean, Launch interactive on →
  `merged — close VS Code; folder is then removed`, 👤, attention NONE,
  rank `KEPT_RANK`;
- closed issue with a remembered PR (`RowMemory(last_pr_number=5)`) → `merged — …`;
- closed issue, no merge sign → `closed — close VS Code; folder is then removed`;
- dirty → `…; folder kept (local work)`;
- Launch interactive off, clean → `merged — close VS Code` and
  `SUPERSEDED_OFF_WHY` in `row.why`;
- open, `stale=True` → `status moved on — …`; rank not `KEPT_RANK`;
- open, `is_ineligible=True` → `status moved on — …`;
- open, eligible → `continue in VS Code`;
- unknown issue facts → `continue in VS Code`;
- zombie and 2+ sessions keep their texts;
- the Status cell keeps the label (`STATUS_COLUMN.text(row)`).

`test_kept_merged.py`: `has_active_session` true / false cases (none, inactive,
`.to_be_deleted` sibling ignored, two live); a closed session row with an
*inactive* session keeps its attention (existing test stays green).

`test_merged.py`: `is_merged_issue` cases (label, remembered PR, neither,
`ignore_status` label); selector behaviour unchanged.

Probe test: add `"merged —"`, `"closed —"`, `"status moved on —"` to the
`KEEP_ACTIVE` prefixes.
