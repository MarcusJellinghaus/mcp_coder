# Step 2 — Pure budget policy `hub/core/rate_budget.py`

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
Implement step 2 only, test first. Run format, pylint, pytest (fast unit set,
`-n auto`), mypy and lint-imports; all must pass. This step is one commit.

## WHERE

- New: `src/mcp_coder/hub/core/rate_budget.py`
- New: `tests/hub/core/test_rate_budget.py`

## WHAT

```python
RATE_LIMIT: PartKey[Mapping[str, RateLimitStatus]] = PartKey("rate_limit")
"""Global fact: GitHub budget per resource (only ``COUNTED_RESOURCES``)."""

COUNTED_RESOURCES: tuple[str, ...] = ("core", "graphql")

def utc_now() -> datetime: ...                       # datetime.now(UTC)

def snapshot_status(snapshot: HubSnapshot) -> Mapping[str, RateLimitStatus] | None: ...

def lowest_ratio(
    status: Mapping[str, RateLimitStatus] | None, now: datetime
) -> tuple[str, RateLimitStatus] | None: ...

def stretch_factor(
    status: Mapping[str, RateLimitStatus] | None, now: datetime
) -> float | None: ...                               # None = pause until reset

class BudgetIntervalPolicy:
    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None: ...
    def interval_for(self, item: FactSource | Cycle, snapshot: HubSnapshot) -> timedelta | None: ...
```

## HOW

- Imports: `RateLimitStatus` from `mcp_coder.mcp_workspace_github`; `PartKey`,
  `HubSnapshot` from `.model`.
- `FactSource` (`.sources.base`) and `Cycle` (`.cycles.base`) are imported **only
  under `if TYPE_CHECKING:`** — `sources/__init__` will import
  `sources/rate_limit.py`, which imports this module; a runtime import here would
  be a cycle. The module uses `from __future__ import annotations`.
- The policy satisfies H1a's `IntervalPolicy` protocol (`hub/core/scheduler.py`).
  The scheduler calls it only for `cost == "github"` items, so the policy has no
  `cost` branch.
- Docstrings say what and why (expired record = full budget, because the record
  does not refresh while polls are paused).

## ALGORITHM

```
snapshot_status: fact = snapshot.global_facts.get(RATE_LIMIT); return fact.value if fact else None
lowest_ratio: known = [(n, s) for n, s in (status or {}).items() if s.limit > 0]
              ratio(s) = Fraction(1) if s.reset_at <= now else Fraction(s.remaining, s.limit)
              return min(known, key=ratio) if known else None
stretch_factor: low = lowest_ratio(status, now); if low is None: 1.0
                _, s = low; if s.reset_at <= now: 1.0
                if s.remaining*20 < s.limit: None; elif s.remaining*5 < s.limit: 4.0
                elif s.remaining*2 < s.limit: 2.0; else 1.0
interval_for: f = stretch_factor(snapshot_status(snapshot), clock()); None if f is None else item.interval * f
```

## DATA

- `lowest_ratio` → `(resource_name, RateLimitStatus)` or `None` (all unknown).
- `stretch_factor` → `1.0`, `2.0`, `4.0` or `None`.
- `interval_for` → `timedelta` (`interval × factor`) or `None` (paused).

## Tests (write first) — `tests/hub/core/test_rate_budget.py`

Helper: `_status(remaining, limit=5000, reset_at=NOW + 10 min, observed_at=NOW)`
→ `RateLimitStatus(limit, remaining, limit - remaining, reset_at, observed_at)`.
Use `NOW`, `FakeClock`, `FakeSource`, `FakeCycle`, `make_snapshot` from
`tests.hub.conftest`.

1. `stretch_factor` table on `{"core": _status(r)}` at `NOW`:
   2500 → 1.0 (exactly 50 %), 2499 → 2.0, 1500 → 2.0 (30 %), 1000 → 2.0
   (exactly 20 %), 999 → 4.0, 500 → 4.0 (10 %), 250 → 4.0 (exactly 5 %),
   249 → None, 100 → None (2 %).
2. `reset_at == now` and `reset_at < now` at 2 % → 1.0.
3. `None`, `{}`, `{"core": _status(0, limit=0)}` → 1.0.
4. One resource unknown: `{"core": limit 0, "graphql": 10 %}` → 4.0.
5. Lower ratio decides: core 30 %, graphql 10 % → 4.0; `lowest_ratio` returns
   `"graphql"`.
6. Expired resource counts as full: core 1 % expired, graphql 30 % live → 2.0.
7. `BudgetIntervalPolicy(clock=FakeClock())` with
   `make_snapshot(global_facts={RATE_LIMIT: Fact(status, NOW)})`:
   - `FakeSource(cost="github", interval=3 min)` at 30 % → 6 min; at 10 % →
     12 min; at 2 % → `None`; no fact → 3 min.
   - `FakeCycle()` with `cycle.cost = "github"` at 30 % → 2 × its interval.
   - Clock advanced past `reset_at` at 2 % → the item's own interval.
8. `current_intervals([local FakeSource, github FakeSource], policy, snapshot)`
   at 2 % → local keeps its interval, github is `None`.
