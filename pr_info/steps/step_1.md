# Step 1 — `issue_cache` interval 3 min → 70 s

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Test first: change the interval assertion, run it (fails), then change the source
> and the docs. Run mypy, ruff and the targeted pytest (unit filter from CLAUDE.md)
> for `tests/hub/core/sources/test_issue_cache.py` and
> `tests/hub/core/footer/test_rate_limit.py`; all must pass. Format, then one
> commit: `feat(hub): poll the issue list every 70 s (#1725)`.

## WHERE

- `src/mcp_coder/hub/core/sources/issue_cache.py` — `IssueCacheSource.interval`
- `tests/hub/core/sources/test_issue_cache.py` — the spec test asserting
  `source.interval == timedelta(minutes=3)` (around line 141)
- `docs/hub/data-model.md` §4.2 (line ~211): "incremental (default 3 min, D-08)"
- `docs/hub/data-inventory/hub-memory-and-settings.md` — the "poll / cycle intervals"
  row: "issue 3 min"
- `src/mcp_coder/hub/core/footer/rate_limit.py` — `_stretch_line` (line ~45): reads
  `IssueCacheSource.interval` and floors it to whole minutes
- `tests/hub/core/footer/test_rate_limit.py` — the tooltip assertions
  `"polls every 6 min instead of 3"` (~105) and `"polls every 3 min"` (~114, ~133)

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

`footer/rate_limit.py`:

```python
def _duration(seconds: float) -> str:
    """Return ``seconds`` as ``"<n> min"`` when whole minutes, else ``"<n> s"``."""

def _stretch_line(factor: float | None, until: datetime | None) -> str:
    # base = IssueCacheSource.interval.total_seconds(); no integer-minute flooring
```

## HOW

- Test: `assert source.interval == timedelta(seconds=70)`.
- Staleness derives from the interval; no change there.
  `tests/hub/core/cycles/test_interactive_launch.py` asserts 3 min for a *cycle* —
  leave it alone.
- The footer tooltip reads `IssueCacheSource.interval`: today
  `int(total_seconds // 60)` turns 70 s into "1 min". Change `_stretch_line` to format
  via `_duration`: `"polls every 70 s"`, stretched
  `"polls every 140 s instead of 70 s"`; paused line unchanged.
- Update the three assertions in `tests/hub/core/footer/test_rate_limit.py` to the
  new wording (test first, together with the interval assertion). Add one
  parametrized test of `_duration`: `180 → "3 min"`, `70 → "70 s"`, `140 → "140 s"`.
- Docs: replace "default 3 min" with "default 70 s" in data-model §4.2 and
  "issue 3 min" with "issue 70 s" in hub-memory-and-settings.md. Nothing else.

## ALGORITHM

```
_duration(s): return f"{s / 60:g} min" if s % 60 == 0 else f"{s:g} s"
_stretch_line: base = interval seconds
  paused -> unchanged; factor None or 1.0 -> f"polls every {_duration(base)}"
  else -> f"polls every {_duration(base * factor)} instead of {_duration(base)}"
```

## DATA

No new data structures.
