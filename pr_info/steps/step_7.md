# Step 7 — fix-conflict: plain words in `_fail`'s `Reason` comment field

## LLM prompt

> Read `pr_info/steps/summary.md` (design section 1) and this file, `pr_info/steps/step_7.md`.
> Steps 1–6 are done; `comment_reason` exists in `src/mcp_coder/workflow_steps/rebase.py`. Implement
> step 7 only: `_fail` in `src/mcp_coder/workflows/fix_conflict/core.py` writes `comment_reason(outcome)`
> into `Reason` instead of the raw `outcome.reason`. Tests first (TDD), then code. Run mypy, ruff and the
> targeted unit tests below, format, commit once.

## WHERE

- `src/mcp_coder/workflows/fix_conflict/core.py` — `_fail`
- `tests/workflows/fix_conflict/test_core.py` — `test_unresolved_outcomes_go_to_pr_merge_conflict`

## WHAT / HOW

Import `comment_reason` from `mcp_coder.workflow_steps.rebase`. In `_fail`'s `fields`:

```python
("Reason", None if outcome.ok else comment_reason(outcome)),
```

Unchanged: the files field (`Likely conflicting files` / `Uncommitted files`), the separate `LLM rebase`
field, `Next step` = `BRANCH_MOVED_NEXT_STEP` for `branch_moved`, and the WorkflowFailure message
(`f"{verdict} - {plain_reason(outcome, branch)}"`, which keeps `llm_detail`).

## ALGORITHM

```
reason_field = None if outcome.ok else comment_reason(outcome)
# comment_reason: BRANCH_MOVED_REASON for branch_moved, else plain map text
# (no llm_detail: the comment has its own "LLM rebase" field; no files: own files field)
```

## DATA

`**Reason:**` values: `rebase stopped on conflicts`, `push failed`,
`uncommitted changes in the working tree`, `BRANCH_MOVED_REASON`; absent for `ok`.

## Tests (write first) — `tests/workflows/fix_conflict/test_core.py`

In `test_unresolved_outcomes_go_to_pr_merge_conflict`'s params:
- `dirty`: `"**Reason:** conflict"` → `"**Reason:** rebase stopped on conflicts"`
- `unknown_failed_rebase`: `"**Reason:** push_failed"` → `"**Reason:** push failed"`
- `dirty_tree`: `"**Reason:** dirty_tree"` → `"**Reason:** uncommitted changes in the working tree"`
- `llm_detail`: present `"**Reason:** conflict"` → `"**Reason:** rebase stopped on conflicts"`; add
  `"**Reason:** rebase stopped on conflicts - "` to `absent` (no `llm_detail` in Reason).
  `"**LLM rebase:** markers remain in a.py"` stays in `present`; the `message` column is unchanged.
- `no_pr` (`ok`): still no `**Reason:**`.
- New param: `RebaseOutcome("branch_moved", "main", "abc1234")` with a dirty state →
  `f"**Reason:** {BRANCH_MOVED_REASON}"` and `f"**Next step:** {BRANCH_MOVED_NEXT_STEP}"`.

## Checks

Unit filter from the summary; test path `tests/workflows/fix_conflict`. Then mypy, ruff, format, commit.
