# Step 5 — Actions: issue-only actions skip PR rows, favourites on PR rows, prune

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_5.md`). Steps 1–4 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest command below; all must pass. One commit. PR rows do not
reach the snapshot yet (step 6); this step makes the actions ready for them first, so
no commit lets an issue-only action run on a PR row.

## WHERE

- `src/mcp_coder/hub/core/actions/open_issue.py`, `refresh_issue.py`, `issue_history.py` (modify `applies`)
- `src/mcp_coder/hub/core/actions/favourites.py` (modify `_applies_add`)
- `src/mcp_coder/hub/core/rows/favourites.py` (modify `prune_local_favourites`)
- `src/mcp_coder/hub/core/sources/pr_health.py` (add `open_pr_numbers`)
- `src/mcp_coder/hub/core/engine.py` (pass the open PR numbers to the prune; 1–2 lines)
- `tests/hub/core/actions/test_pr_row_actions.py` (new; action `applies` only)
- `tests/hub/core/rows/test_favourites.py` (extend; prune cases)

## WHAT

```python
# actions/open_issue.py, refresh_issue.py, issue_history.py — replace `_always`
def _issue_row(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is an issue row; ``run`` guards a missing row."""
    del repo, snapshot
    return row is None or row.kind == "issue"

# rows/favourites.py
def prune_local_favourites(
    stored: Sequence[str], snapshot: HubSnapshot, registry: RepoRegistry,
    open_prs: Mapping[str, frozenset[int]] | None = None,   # casefolded full name → open PR numbers
) -> list[str]: ...

# sources/pr_health.py
def open_pr_numbers(snapshot: HubSnapshot) -> Mapping[str, frozenset[int]]:
    """Return ``OpenPrs.open_numbers`` of the snapshot's ``OPEN_PRS`` fact; ``{}`` without one."""
```

## HOW

- `_applies_add` (`actions/favourites.py`): when `row.kind == "pr"`, return
  `not is_favourite(row)`. Issue rows stay as today.
- The open PR numbers come in as a parameter; `rows/favourites.py` does not import
  `sources.pr_health`. There is no cycle to avoid: since step 3, `sources.pr_health`
  reads favourites only through the dependency-free `favourite_entries` and never
  imports the `rows` package, whose import already loads `sources.pr_health`
  (`rows.merged` → `assess` → `assess.attention` / `assess.pr_cell`). The parameter
  keeps `prune_local_favourites` a pure function of its inputs.
- `engine._prune_local_favourites`:
  `prune_local_favourites(current, snapshot, registry, open_pr_numbers(snapshot))`.
- The Status column's double-click (`REFRESH_ISSUE`) now skips PR rows through `applies`,
  so the column needs no change.

## ALGORITHM (prune, per entry with a trusted repo)

```
issue = snapshot.issues.get((ref.full_name, n))
numbers = (open_prs or {}).get(ref.full_name.casefold())   # None = list not fetched OK
if issue is not None and issue["state"] == "open": keep
elif numbers is None: keep                                  # cannot tell a PR from a gone issue
elif n in numbers: keep                                     # open PR
else: drop
```

`pr_health` fetches the open-PR list for every repo holding an entry that is not an
open issue (step 3), so closed-issue entries are still pruned on the next run.

## DATA

Unchanged return types. `open_prs=None` behaves as `{}` (keep every non-open-issue entry).

## Tests (write first)

`tests/hub/core/actions/test_pr_row_actions.py` (hand-built `kind="pr"` rows):

- `OPEN_ISSUE`, `REFRESH_ISSUE` and `HISTORY` `applies` is False for a `kind="pr"` row
  and True for an issue row.
- `OPEN_PR` applies to a PR row (its `PR_CELL` has a number).
- `ADD_FAVOURITE` applies to a non-favourite PR row and not to a favourite one;
  `REMOVE_FAVOURITE` applies to a local-favourite PR row.

`tests/hub/core/rows/test_favourites.py` (prune, next to the existing prune tests):

- a PR entry whose number is in `open_prs` is kept;
- a PR entry missing from a fetched list is dropped;
- a PR entry with no list for its repo is kept;
- a closed-issue entry is dropped when the list was fetched and lacks it;
- existing issue cases are unchanged (adjust only calls whose expected result depended
  on the old "missing issue → drop" rule without a PR list; pass `open_prs` there).

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/actions", "tests/hub/core/rows/test_favourites.py", "tests/hub/core/test_engine_local_favourites.py"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
