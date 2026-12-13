# Step 4 — Post-merge `pr_health` force

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 5, Decisions) and this file.
> Implement step 4 only, test first, then make all project checks pass. One
> commit.

## WHERE

- `src/mcp_coder/hub/core/actions/merge.py`
- `tests/hub/core/actions/test_merge.py`

## WHAT

```python
def _force_repo_prs(ctx: ActionContext, repo_full_name: str) -> Mapping[str, frozenset[IssueKey]]:
    """Return the pr_health force marks for the repo's active issue rows with a PR."""
```

## HOW

- Keys: rows of `ctx.snapshot.scope_rows` with `row.kind == "issue"`,
  `"active" in row.selected_by`, `row.key[0].casefold() == repo_full_name.casefold()`
  and a `PR_CELL` whose `number` is not `None` (the merged row included).
- In `_run`, once `merged = outcome.label_id == "merged"`, set
  `force = _force_repo_prs(ctx, row.key[0]) if merged else {}` and pass
  `force=force` to the three returns after the merge (label write failed,
  not written / labels off, written). The exception path and not-merged
  outcomes keep only the existing `refresh`.
- `engine_actions._finish` already applies `result.force` before the
  requested refresh — no engine change.

## ALGORITHM

```
keys = {row.key for row in scope_rows
        if kind == "issue" and "active" in selected_by and same repo
        and PR_CELL number is not None}
return {SOURCE_NAME: frozenset(keys)} if keys else {}
```

## DATA

`ActionResult.force == {"pr_health": frozenset[IssueKey]}` on merged outcomes.

## Tests (write first)

- merged + label written → `force["pr_health"]` holds every active issue row of
  the repo with a PR number; not rows of another repo, not rows without a PR,
  not PR rows (`kind == "pr"`), not context rows.
- merged + label write failed (`ok=False`) and merged + `update_issue_labels`
  off → same force.
- not merged (e.g. `dirty`) and the exception path → no force; `refresh` as
  before.
