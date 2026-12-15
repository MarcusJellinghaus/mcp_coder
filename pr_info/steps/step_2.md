# Step 2 — `BuildRefreshSource`: `keys` switch

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
test-first: write the tests below, then change `BuildRefreshSource`. Defaults must keep
today's behaviour; the existing `test_build_refresh*.py` tests must pass unchanged. One
commit.

## WHERE

- `src/mcp_coder/hub/core/sources/build_refresh.py`
- New: `tests/hub/core/sources/test_build_refresh_watch.py`

## WHAT

```python
class BuildRefreshSource:
    def __init__(
        self,
        *,
        refresh: Refresh = refresh_issue_in_cache,
        manager_factory: Callable[[str], IssueManager] = _manager,
        clock: Callable[[], datetime] = utc_now,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
    ) -> None: ...

    def _finished_todo(self, ctx: PollContext, keys: frozenset[IssueKey], now: datetime) -> ...
    def _started_todo(self, ctx: PollContext, keys: frozenset[IssueKey], now: datetime) -> ...
```

## HOW

- `poll` computes the covered keys once and passes them to both todo methods, which use
  them where they read `ctx.active_keys` today.
- Update the module, class and method docstrings: "active issue" → "covered issue
  (`keys()` when given, else the active keys)".

## ALGORITHM

```
keys = self._keys() if self._keys is not None else ctx.active_keys
finished = self._finished_todo(ctx, keys, now)
started, at = self._started_todo(ctx, keys, now)
... rest of poll unchanged
```

## DATA

`SourceResult` unchanged.

## Tests (`test_build_refresh_watch.py`)

Reuse `FakeRefresh`, `_source`-style construction, `_finished`, `_ctx`, `K5`, `K6` from
`test_build_refresh.py` (build the source with `keys=` directly).

- With `keys=lambda: frozenset({K6})` and `active=()`: a finished build of `K6` is
  refreshed, one of `K5` is not.
- With `keys=lambda: frozenset()`: nothing is refreshed even when the keys are active.
- A started build (`STARTED_BUILDS`) of a watched, non-active key is read (reuse the
  helpers of `test_build_refresh_started.py`).
