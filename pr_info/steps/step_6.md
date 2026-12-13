# Step 6 — `PrHealthSource`: fast `unknown` recheck with retry cap and `wake_at()`

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 7, Decisions) and this file.
> Step 5 is done (`SourceRunner.due_locked` honours a source's `wake_at()`).
> Implement step 6 only, test first, then make all project checks pass. One
> commit.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py`
- `tests/hub/core/sources/test_pr_health_unknown_recheck.py` (new;
  `test_pr_health.py` is already 647 lines — reuse its fakes/fixtures by import)
- Docs: `docs/hub/data-model.md` (`mergeable_state` `unknown` row: "re-assess
  in 20 s, 3 times, then 2 min"), `docs/hub/data-inventory/pr.md` and
  `docs/hub/data-inventory/hub-memory-and-settings.md` (throttle cadence)

## WHAT

```python
UNKNOWN_RECHECK = timedelta(seconds=20)
UNKNOWN_RETRIES = 3

@dataclass(frozen=True)
class _Entry:
    fact: Fact[PrHealth]; next_due: datetime | None; last_pr: int | None = None
    unknown_streak: int = 0

@dataclass(frozen=True)
class _PrEntry:  # existing fields + unknown_streak: int = 0

def _next_due(health: PrHealth, now: datetime, streak: int) -> tuple[datetime | None, int]:
    """Return (next_due, new unknown streak) of a fresh assessment."""

class PrHealthSource:
    def wake_at(self) -> datetime | None:
        """Return the wake computed at the end of the last poll."""
```

## HOW

- `_remember(key, health, now)`: `prev = self._memory.get(key)`;
  `next_due, streak = _next_due(health, now, prev.unknown_streak if prev else 0)`;
  store both on `_Entry`.
- `_pr_health(...)` returns `(health, error, next_due, streak)`; `_pr_row`
  stores `streak` on `_PrEntry`. Served-from-memory and failure paths keep /
  reset the streak (failure → 0, `now + RECHECK` as today).
- `_failed` stores `unknown_streak=0`.
- At the end of `poll` (after `_pr_memory` is pruned) set
  `self._wake = min(next_due of entries in _memory and _pr_memory with 1 <= unknown_streak <= UNKNOWN_RETRIES)`,
  `None` when there is none. `__init__` sets `self._wake = None`.
- `wake_at()` only returns `self._wake` (never iterates the dicts: called from
  the tick thread).
- `RECHECK` and `interval` stay 2 min.

## ALGORITHM

```
def _next_due(health, now, streak):
    if is_final(health): return None, 0
    if health.mergeable_state != "unknown": return now + RECHECK, 0
    streak += 1
    return (now + UNKNOWN_RECHECK if streak <= UNKNOWN_RETRIES else now + RECHECK), streak
```

## DATA

`_Entry.unknown_streak` / `_PrEntry.unknown_streak`: consecutive `unknown`
assessments; `wake_at()` → `datetime | None`.

## Tests (write first, injected clock as in `test_pr_health.py`)

- issue row, `mergeable_state == "unknown"`: `wake_at() == now + 20 s`; a poll
  at +20 s re-assesses (fake `assess_pr` called again); after the 4th
  consecutive `unknown` the entry is next due after `RECHECK` and `wake_at()`
  is `None`;
- `unknown` then `clean` → streak reset, `wake_at()` `None`;
- a poll before the due time (minus `GRACE`) serves from memory;
- PR row (`_pr_health`) follows the same rule and contributes to `wake_at()`;
- forced key after a merge: final `clean` → forced poll returns `unknown` →
  `wake_at()` ≤ 30 s after the forced poll; then a second poll with the
  injected clock at `wake_at()`, the fake `mergeable_state` now returning
  `dirty` → the key's fact shows the conflict (`merge_conflict` true) and
  `wake_at()` is `None` (the "~30 s" acceptance: forced poll → `unknown` →
  wake → conflict).
