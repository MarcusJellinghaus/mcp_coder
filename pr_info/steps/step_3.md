# Step 3 — `PrHealthSource`: `keys` and `select` switches

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
test-first: write the tests below, then change `PrHealthSource`. Defaults must keep
today's behaviour; the existing `test_pr_health*.py` tests must pass unchanged.
`pr_health.py` is close to the 750-line CI limit and not allowlisted: keep the change to a
few lines. One commit.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py`
- New: `tests/hub/core/sources/test_pr_health_watch.py` (`test_pr_health.py` and
  `test_pr_health_open_prs.py` are too full)

## WHAT

```python
class PrHealthSource:
    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = utc_now,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
        select: Callable[[IssueKey, IssueData], bool] | None = None,
    ) -> None: ...
```

- `keys`: candidate issues instead of `displayed_issue_keys(ctx.snapshot)`.
- `select`: an extra condition per candidate, applied next to `is_assessed`, re-evaluated
  on every poll.

## HOW

- Only the selection at the top of `poll` changes; everything downstream (`selected`,
  `_in_rows`, `_needs_list`, memory trimming) works on the result as today.
- Extend the class docstring by one line naming both switches.
- `pr_health.py` must stay ≤ 750 lines and `poll` within C901 15.
  - C901 trips → move the selection loop into a private helper in the same file.
  - Line limit trips → move an existing module-level helper of `pr_health.py` (one that
    `PrHealthSource` only calls) into `pr_health_rules.py` or `open_prs.py` with
    `move_symbol`, so the imports are updated; a same-file helper does not cut lines.

## ALGORITHM

```
keys = self._keys() if self._keys is not None else displayed_issue_keys(ctx.snapshot)
for key in sorted(keys):
    issue = ctx.snapshot.issues.get(key)
    if issue is not None and is_assessed(key, issue, keys, parents) \
            and (self._select is None or self._select(key, issue)):
        selected[key] = issue
```

## DATA

`SourceResult` unchanged.

## Tests (`test_pr_health_watch.py`)

Reuse `Env`, `fixture_env`, `_ctx`, `_issue`, `REPO` and the label constants of
`test_pr_health.py` (import as `test_pr_health_unknown_recheck.py` does).

- `keys` replaces the displayed rows: a key in `keys()` but not a row is assessed; a row
  not in `keys()` is not.
- Closed issues and parents are still skipped with `keys` set.
- An issue reaching status-10 during the watch gets PR health: `select` =
  "label `PR_CREATED` present"; first poll with the issue at another status → not
  assessed; second poll with the issue relabelled to `PR_CREATED` → assessed.
- `keys=lambda: frozenset()` → no `assess_pr` call.
