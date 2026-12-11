# Step 4 — merge: plain outcome line and plain comment fields

## LLM prompt

> Read `pr_info/steps/summary.md` (design section 1, "Example lines") and this file,
> `pr_info/steps/step_4.md`. Steps 1–3 are done. Implement step 4 only, in
> `src/mcp_coder/workflow_steps/merge.py`: log one OUTPUT outcome line for every non-ok rebase and use
> `comment_reason` in the comment fields. Tests first (TDD), then code. Run mypy, ruff and the targeted
> unit tests below, format, commit once.

## WHERE

- `src/mcp_coder/workflow_steps/merge.py` — `run_auto_merge` (rebase block), `_failed`, `_conflict_fields`
- `tests/workflow_steps/test_merge.py` (`TestRunAutoMerge…` rebase tests ~lines 375–440)
- `tests/workflow_steps/test_merge_reasons.py` — adjust only if it asserts raw `Reason` values

## WHAT / HOW

Import `comment_reason` and `rebase_outcome_line` from `mcp_coder.workflow_steps.rebase`.

- `run_auto_merge`: replace `logger.log(OUTPUT, "Auto-merge: rebase hit a conflict")` with one line
  logged for every non-ok rebase, before the conflict branch. merge logs it at OUTPUT for every reason (D2/D3).
- `_conflict_fields`: `("Reason", comment_reason(rebase))`.
- `_failed`: `("Reason", comment_reason(rebase))`. Keep `Base`, `Next step` for `branch_moved`, and
  `_failed`'s `WARNING: Auto-merge failed: …` unchanged. `Merge outcome` / `Mergeable state` unchanged.

## ALGORITHM

```
rebase = _attempt_rebase_and_push(target)
if not rebase.ok:
    logger.log(OUTPUT, "%s", rebase_outcome_line(rebase, branch, "Auto-merge: "))
if rebase.reason == "conflict":
    return MergeOutcome("pr_merge_conflict", _conflict_fields(rebase))
if not rebase.ok: ... (unchanged: reset on push_failed, return _failed(result, state, rebase))
```

## DATA

- Conflict line: `Auto-merge: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)`
  (plus ` - aborted, branch unchanged` when verified).
- Conflict comment fields: `Stage: Auto-merge rebase`, `Reason: rebase stopped on conflicts`, `Base`,
  `Likely conflicting files: a.py, b.py`.
- `_failed` `Reason`: `push failed`, `rebase failed`, `BRANCH_MOVED_REASON`, … (plain words).

## Tests (write first) — `tests/workflow_steps/test_merge.py`

- `test_rebase_conflict_is_pr_merge_conflict`: expected `"Reason": "rebase stopped on conflicts"`; add
  `caplog` (level OUTPUT) and assert the OUTPUT line
  `"Auto-merge: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)"` is logged.
- `test_push_failed_resets_and_is_merge_failed`: `Reason == "push failed"`.
- `test_other_rebase_failure_no_reset`: `Reason == "rebase failed"`.
- `test_branch_moved_adds_next_step_no_reset`: `Reason == BRANCH_MOVED_REASON` (import it).
- New: a non-conflict failure (e.g. `rebase_failed`) logs its `Auto-merge: rebase failed` line at OUTPUT.

## Checks

Unit filter from the summary; test paths `tests/workflow_steps/test_merge.py`,
`tests/workflow_steps/test_merge_reasons.py`. Then mypy, ruff, format, commit.
