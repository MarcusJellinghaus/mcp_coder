# Step 3 — `refresh_issue` marks the row for `pr_health`; docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only
> (steps 1 and 2 are done: `is_assessed`, `ActionResult.force` and the engine
> plumbing exist). TDD: write the tests first, then the code. Run format, mypy, ruff,
> the targeted unit tests (`tests/hub/core/actions/test_refresh_issue.py`), then the
> full unit suite once (unit filter from `.claude/CLAUDE.md`). One commit.

## WHERE

- `src/mcp_coder/hub/core/actions/refresh_issue.py`
- `tests/hub/core/actions/test_refresh_issue.py`
- `docs/hub/architecture.md`
- `docs/hub/data-model.md`

## WHAT

`_refresh(ctx: ActionContext, row: RowView | None) -> ActionResult` — same signature.
New imports:

```python
from ..sources.pr_health import SOURCE_NAME as PR_HEALTH
from ..sources.pr_health import is_assessed
```

## HOW

After `refresh_issue_in_cache` returned data (not `None`), decide with the shared
helper, using the **re-read** issue data, the row's own active flag and the last
published snapshot's parents. Guards, the gone-issue path and exception handling stay
as they are. Update the `_refresh` docstring (the refresh also re-checks the PR of an
issue `pr_health` assesses) and the module docstring.

## ALGORITHM

```
data = refresh_issue_in_cache(...)
if data is None: return removal (unchanged)
active = frozenset({row.key}) if "active" in row.selected_by else frozenset()
base = ActionResult(ok=True, issues={key: Fact(data, read_at)}, memory={...})   # as today
if is_assessed(row.key, data, active, ctx.snapshot.links.is_parent):
    return replace(base, force={PR_HEALTH: frozenset({row.key})}, refresh={PR_HEALTH: False})
return base
```

(Building the `ActionResult` once with conditional `force` / `refresh` dicts is fine
too — keep whichever reads simpler.)

## DATA

- Assessed issue: `ActionResult(ok=True, issues=…, memory=…, force={"pr_health":
  frozenset({key})}, refresh={"pr_health": False})`.
- Not assessed (closed since the last publish, row not `active`, parent): as today,
  `force == {}` and `refresh == {}`.

## Tests (write first) — `tests/hub/core/actions/test_refresh_issue.py`

`make_row()` has `selected_by=("active",)`; `make_issue(1)` is open; `_ctx()` uses
`make_snapshot()` (empty `LinkIndex`). Add an optional `snapshot` parameter to `_ctx`
for the parent case.

1. Assessed issue: `force == {"pr_health": frozenset({KEY})}` and
   `refresh == {"pr_health": False}`; issue fact and memory update as before.
2. Not assessed, parametrized:
   - re-read issue closed (`make_issue(1, state="closed")`);
   - row not active (`make_row(selected_by=("favourite",))` or any tuple without `"active"`);
   - parent (`make_snapshot(links=LinkIndex(is_parent=frozenset({KEY})))`)
   → `force == {}` and `refresh == {}`.
3. Existing test `test_refresh_returns_issue_fact_and_memory_update` keeps passing
   (adjust only if it compares whole results); `test_refresh_of_gone_issue_removes_it`
   stays `ActionResult(ok=True, removed_issues=frozenset({KEY}))`.

## Docs

- `docs/hub/architecture.md`, "One issue" row (line ~114): add that Refresh issue /
  double-click Status (F7) also re-checks the issue's PR through the `pr_health`
  source with cached results bypassed (only when that source assesses the issue);
  a finished build (F2) re-reads the issue only.
- `docs/hub/architecture.md`, "PR health" row (line ~119): add "a Refresh issue
  forces a re-check: `bypass_prs` for the known PR, branch entry invalidated".
- `docs/hub/data-model.md` §4.6 (line ~285): one sentence — Refresh issue marks the
  key; the next `pr_health` run re-assesses it regardless of `next_due`, loading
  `PullRequestCache` with `bypass_prs` and invalidating the branch entry; marks are
  put back when the run does not end `DONE`.

## Commit

`feat(hub): Refresh issue also re-checks the row's PR`
