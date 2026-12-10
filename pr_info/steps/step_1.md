# Step 1 — `issue_cache` interval 3 min → 70 s

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Test first: change the interval assertion, run it (fails), then change the source
> and the docs. Run mypy, ruff and the targeted pytest (unit filter from CLAUDE.md)
> for `tests/hub/core/sources/test_issue_cache.py`; all must pass. Format, then one
> commit: `feat(hub): poll the issue list every 70 s (#1725)`.

## WHERE

- `src/mcp_coder/hub/core/sources/issue_cache.py` — `IssueCacheSource.interval`
- `tests/hub/core/sources/test_issue_cache.py` — the spec test asserting
  `source.interval == timedelta(minutes=3)` (around line 141)
- `docs/hub/data-model.md` §4.2 (line ~211): "incremental (default 3 min, D-08)"
- `docs/hub/data-inventory/hub-memory-and-settings.md` — the "poll / cycle intervals"
  row: "issue 3 min"

Precondition: the test asserting `timedelta(minutes=3)` for `IssueCacheSource` exists.
If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHAT

```python
class IssueCacheSource:
    interval = timedelta(seconds=70)
    # Not 60 s: mcp-workspace skips a repo fetched within
    # DUPLICATE_PROTECTION_SECONDS (60, inclusive), and sources run
    # start-to-start, so 60 s would refresh a repo only about every 2 min.
```

## HOW

- Test: `assert source.interval == timedelta(seconds=70)`.
- No other code reads the 3-min value (staleness derives from the interval).
  `tests/hub/core/cycles/test_interactive_launch.py` asserts 3 min for a *cycle* —
  leave it alone.
- Docs: replace "default 3 min" with "default 70 s" in data-model §4.2 and
  "issue 3 min" with "issue 70 s" in hub-memory-and-settings.md. Nothing else.

## ALGORITHM

None (constant change).

## DATA

No new data structures.
