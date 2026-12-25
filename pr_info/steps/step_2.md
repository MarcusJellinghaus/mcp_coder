# Step 2 — Row action "Refresh PR"

Issue #1937, section 2 (Refresh PR). See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_2.md`. Implement step 2
> only: a row action "Refresh PR" for PR rows that re-checks the PR through the
> `pr_health` source with cached results bypassed. Write the tests first, then the
> implementation. Finish with one commit containing tests, implementation and the doc
> line, with all checks passing.

## WHERE

- `src/mcp_coder/hub/core/actions/refresh_issue.py` — add `REFRESH_PR` next to `REFRESH_ISSUE`
- `src/mcp_coder/hub/core/actions/__init__.py` — import and register `REFRESH_PR` like `REFRESH_ISSUE`
- `docs/hub/architecture.md` — the refresh table row "One issue" (on demand, R-71): add
  that PR rows have "Refresh PR", which forces a `pr_health` re-check of that PR
- Tests: `tests/hub/core/actions/test_pr_row_actions.py`, `tests/hub/core/actions/test_refresh_issue.py`

## WHAT

```python
def _pr_row(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is a PR row; ``run`` guards a missing row."""

def _refresh_pr(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Force a ``pr_health`` re-check of the row's PR, cached results bypassed."""

REFRESH_PR = Action(
    id="refresh_pr",
    label="Refresh PR",
    order=121,
    scope="row",
    applies=_pr_row,
    run=_refresh_pr,
    busy_label="refreshing…",
)
```

## HOW

- Same module and the same imports as `REFRESH_ISSUE` (`PR_HEALTH` = `pr_health.SOURCE_NAME`).
- No GitHub call in the action: the `pr_health` source re-reads the forced PR row
  (`_forced_pr_rows` bypasses the PR cache; forced keys skip the throttle).
- Update the module docstring: it now holds both refresh row actions.

## ALGORITHM

```
_pr_row: return row is None or row.kind == "pr"
_refresh_pr:
    if row is None or row.kind != "pr": return ActionResult(ok=False, message="PR not listed")
    return ActionResult(ok=True, force={PR_HEALTH: frozenset({row.key})},
                        refresh={PR_HEALTH: False})
```

## DATA

`ActionResult` with `force` and `refresh` for `pr_health`; no `issues`, no `memory`.

## TESTS

- `test_pr_row_actions.py`: keep `ISSUE_ONLY` as is; add `PR_ONLY = [REFRESH_PR]` with
  `test_pr_only_action_applies_to_pr_row` and `test_pr_only_action_skips_issue_row`.
- `test_refresh_issue.py` (or a new test class there): `REFRESH_PR.run` on a PR row returns
  `ok=True`, `force == {"pr_health": frozenset({key})}`, `refresh == {"pr_health": False}`;
  `run` with `row=None` returns `ok=False`; `REFRESH_PR` is in the registered actions.
- Slow / integration tests: none.
