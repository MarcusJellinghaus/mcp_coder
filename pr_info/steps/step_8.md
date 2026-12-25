# Step 8 — Next Action: an open old session meets a failure status

Issue #1937, section 6, first table (open sessions). See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_8.md`. Implement step 8
> only: in `_superseded_action` (`hub/core/assess/next_action.py`), an open session whose
> open issue moved on to a failure status reads one of the two "new problem" texts, also as
> a why line. Only the display changes. Write the tests first, then the implementation.
> Finish with one commit containing tests, implementation and doc updates, with all
> checks passing.

## WHERE

- `src/mcp_coder/hub/core/assess/next_action.py` — `_superseded_action`, new `_new_problem_action`
- `tests/hub/test_real_data_probe.py` — allowed prefixes: add `"new problem —"` next to
  `"status moved on —"`
- Docs: `docs/hub/data-model.md` and `docs/hub/data-inventory/row-view.md` — the Next
  Action rows of an out-of-date active session: the two new texts, their conditions, 👤,
  no extra attention, why line
- New tests: `tests/hub/core/assess/test_next_action_old_session.py`

## WHAT

```python
NEW_PROBLEM_CLOSE = (
    "new problem — close VS Code for a new session, or type /check_branch_status {n} in this one"
)
NEW_PROBLEM_TYPE = "new problem — type /check_branch_status {n} in the session"

def _new_problem_action(
    part: SessionPart, cell: SessionCell | None, draft: RowDraft, facts: RowFacts,
    ctx: AssessContext,
) -> Next:
    """Return the text of an open session whose issue moved on to a failure status."""
```

## HOW

- In `_superseded_action`, inside the `st.is_stale or st.is_ineligible` branch (open issue,
  status moved on): `if draft.status is not None and draft.status.failure:
  return _new_problem_action(...)`. It returns before the folder tail and before
  `SUPERSEDED_OFF_WHY`.
- `LAUNCH_PREVIEW` from `..sources.issue_cache` (global fact): the issues the hub already
  knows lack a linked branch; no new lookup. A missing fact counts as "not missing".
- `<N>` = `facts.key[1]`. Same command for every failure status.
- The open-session texts keep 👤 and raise no attention (the failure status colours the row).
- An unassigned issue is neither stale nor ineligible, so it keeps `continue in VS Code`
  without extra code.
- Known gap: an ignore-labelled issue (`is_blocked`) is never stale (`is_stale` is not
  computed for it), so a failure status there also keeps `continue in VS Code`. No code
  for it in this step; see the summary's "Decisions" (open question for the issue author).

## ALGORITHM

```
a = part.assessment; st = a.issue_state; on = cell is not None and cell.launch_interactive
preview = ctx.global_facts.get(LAUNCH_PREVIEW)
branch_missing = preview is not None and preview.value is not None and facts.key in preview.value.needs_branch
new_session = (st.is_stale and on and (a.git_status == "Clean" or a.signals.directory_empty)
               and not st.dependency_blocked and not branch_missing)
text = (NEW_PROBLEM_CLOSE if new_session else NEW_PROBLEM_TYPE).format(n=facts.key[1])
draft.why.append(text); return text, TURN_ME
```

## DATA

`Next` = `(text, TURN_ME)`; one why line equal to the text.

## TESTS

- `test_next_action_old_session.py`, using `next_action_rows` helpers (`S99F` is a failure
  status with a session; `KEY` is issue 1; `ON` / `OFF` settings):
  - active, stale, Clean, Launch interactive on, no blocker, no missing branch →
    `NEW_PROBLEM_CLOSE` with `1`, 👤, why line, attention only from the status
  - empty folder with git `No Git` → `NEW_PROBLEM_CLOSE` (set `signals.directory_empty`
    with `dataclasses.replace` on the assessment's `signals`)
  - each failing condition → `NEW_PROBLEM_TYPE`: Launch interactive off (and no
    `SUPERSEDED_OFF_WHY`), git `Dirty`, git `Error` (status not verified), open native
    blocker (`dependency_blocked=True`), issue in `LaunchPreview.needs_branch`,
    ineligible instead of stale
  - not assigned to me (neither stale nor ineligible) → `continue in VS Code`
  - a stale non-failure status (`S04`) keeps `status moved on — close VS Code; …`
    (existing `test_next_action_superseded.py` keeps passing)
- `tests/hub/test_real_data_probe.py`: opt-in, not run by default; only the prefix list changes.
- Slow / integration tests: none.
