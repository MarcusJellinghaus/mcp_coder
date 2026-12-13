# Step 5 — Next Action for `ignore_status` parents

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`: a non-held
issue with an `ignore_status` label shows `—` while sub-issues are open and
`close the epic` (yellow) once all are closed. Tests first, then code. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/next_action.py`
- `tests/hub/core/assess/test_next_action_status.py`
- `tests/hub/core/assess/test_ignore_status.py` (extend)

## WHAT
```python
NO_ACTION = "—"
"""Next action of an ignore_status parent with open sub-issues."""
CLOSE_EPIC = "close the epic"
"""Next action of an ignore_status parent whose sub-issues are all closed."""
```

## HOW
- Import `IGNORED_STATUS` from `.status`.
- In `_action`, insert the branch right after the `if draft.held: ... return _hold_text(...)`
  block and before `step = ...` (so before `merged`, bot and session-eligibility branches).
- Add the rule to the module docstring list: `ignore_status parent → — / close the epic`.
- Why no `is_parent` check: an `Epic`/`Overview` issue without sub-issues is held by its
  own label, so it never reaches this branch (keeps `on hold: label Epic`). Say so in a
  one-line comment.

## ALGORITHM
```
if draft.cells.get(IGNORED_STATUS.name) is not None:
    progress = ctx.links.progress.get(facts.key)
    if progress is not None and progress[0] == progress[1]:
        draft.raise_attention(Attention.YELLOW, "all sub-issues closed")
        return CLOSE_EPIC
    return NO_ACTION
```

## DATA
`draft.next_action`: `"—"` or `"close the epic"`; attention `YELLOW` only for the latter.

## Tests (write first)
In `test_next_action_status.py` (fixture catalogue; `Epic` has `ignore_status` there):
- parent (`LinkIndex(is_parent={KEY}, progress={KEY: (2, 5)})`) → `—`, no attention.
- `progress (5, 5)` → `close the epic`, attention `YELLOW`.
- `is_parent` but no progress entry (`sub_issues_total > 0`, no refs) → `—`.
- non-parent `Epic` → `on hold: label Epic` (unchanged).
- context row → `""`.

In `test_ignore_status.py` (bundled `labels.json`, real contributors), the issue's
acceptance rows: open `Epic` parent at `status-01:created` assigned to me with 2/5
closed → Status `Epic`, Next Action `—`, rank not 1, attention `NONE`; with 5/5 →
`close the epic`, attention `YELLOW`.
