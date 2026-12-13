# Step 2 — Assess every displayed issue row

Change 1 of the issue. See `pr_info/steps/summary.md`, section
"1. Which rows get PR health".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement only this step, test first: the `pr_health` source assesses the
> displayed issue keys (issue rows of `ctx.snapshot.scope_rows`) instead of
> `ctx.active_keys`, and "Refresh issue" forces a PR re-check for any listed
> issue row. Do not add a `PollContext` field and do not touch the engine
> files. Run the project's checks for the changed modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py`
- `src/mcp_coder/hub/core/actions/refresh_issue.py`
- `src/mcp_coder/hub/core/sources/base.py` (`PollContext` docstring only)
- Tests: `tests/hub/core/sources/test_pr_health.py`,
  `tests/hub/core/sources/test_pr_health_open_prs.py` (and any other
  `tests/hub/core/sources/test_pr_health*.py` whose helper builds a
  `PollContext` for this source), `tests/hub/core/actions/test_refresh_issue.py`,
  `tests/hub/core/test_publish_pr_rows.py`

## WHAT

In `sources/pr_health.py`:

```python
def displayed_issue_keys(snapshot: HubSnapshot) -> frozenset[IssueKey]:
    """Return the keys of the issue rows the snapshot lists, before Show and column filters."""
    return frozenset(row.key for row in snapshot.scope_rows if row.kind == "issue")


def is_assessed(
    key: IssueKey,
    issue: IssueData,
    keys: frozenset[IssueKey],
    parents: frozenset[IssueKey],
) -> bool:
    """Return whether the source assesses the issue: displayed, open, not a parent."""
```

Add `displayed_issue_keys` to `__all__`. `is_assessed` only renames its
third parameter (`active_keys` → `keys`); callers pass it positionally.

## HOW

- `PrHealthSource.poll`: replace both uses of `ctx.active_keys` with
  `keys = displayed_issue_keys(ctx.snapshot)`. Everything downstream
  (`selected`, `run.selected`, `_in_rows`, `_previous_rows`) is unchanged and
  so follows the new set.
- Update the docstrings that say "active" for the assessed set: module
  docstring, `PrHealthSource` class docstring, `poll` "Returns", `enabled`
  ("the displayed keys limit what is assessed").
- `src/mcp_coder/hub/core/sources/base.py`: the `PollContext` docstring says
  "expensive sources cover only ``active_keys``"; reword it so `pr_health`
  is the exception: it covers `displayed_issue_keys(ctx.snapshot)` (issue
  rows of `snapshot.scope_rows`) instead. Docstring only.
- `refresh_issue._refresh`: replace the `active = …` line with
  `displayed = frozenset({row.key})` (a listed issue row is always in
  `scope_rows`) and pass it to `is_assessed`. Update the module and function
  docstring ("an issue the ``pr_health`` source assesses" stays true).

## ALGORITHM

```
keys = issue-row keys of ctx.snapshot.scope_rows
for key in sorted(keys):
    issue = snapshot.issues.get(key)
    if issue and is_assessed(key, issue, keys, parents): selected[key] = issue
# rest of poll unchanged
```

## DATA

No new types. `PollContext` is unchanged.

## Tests (write first)

- Test helpers: every `_ctx` that builds a `PollContext` for this source
  passes the selected keys as rows:
  `make_snapshot(issues=..., links=..., scope_rows=tuple(make_row(key=k) for k in keys))`
  (`make_row` / `make_snapshot` from `tests/hub/builders.py`). `active_keys`
  may keep its current value; it is no longer read by this source.
- `test_pr_health.py`:
  - a key whose row is a context row (`make_row(key=k, context=True, selected_by=("groups",))`)
    or picked only by another selector (`selected_by=("favourite",)`) gets a
    `PR` fact and is assessed;
  - an issue that is in `snapshot.issues` but has no row in `scope_rows` is not
    assessed;
  - a PR row (`make_row(key=k, kind="pr")`) key is never assessed as an issue;
  - `displayed_issue_keys` returns only issue-row keys.
- `test_pr_health_open_prs.py`: the PR held (`last_pr`) by a context-row issue
  is not in the `OPEN_PRS` rows (after that issue was assessed once).
- `tests/hub/core/test_publish_pr_rows.py` (acceptance "context/All rows get
  a PR cell"; covers the contributor/publish path the source tests above
  don't): build the `PR` facts for the keys by polling `PrHealthSource` the
  way `test_pr_health.py` does (or, if its fakes can't be reused there, with
  `PrHealth` values like `HEALTH_7`), pass them as `row_facts` to `_state`,
  and publish:
  - a context row (a group view mode where the issue is listed only as
    context; assert `row.context is True`) → its `PR_CELL` has the PR number
    and the health flags (e.g. `CI running`);
  - an All-view row picked by a selector other than `active`
    (`select_all(name=..., scopes=("all",))` with `view_mode` `all`; assert
    `"active" not in row.selected_by`) → same;
  - in both cases the PR is not a child of `PR_GROUP_KEY` (R-43 "never in
    both", with the `OPEN_PRS` rows the source produced).
- `test_refresh_issue.py`: the `"not-active"` case (row selected by
  `favourite`) now forces `pr_health`; move it to the forcing test. The
  `closed` and `parent` cases still do not force.
