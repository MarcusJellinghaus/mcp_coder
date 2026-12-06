# Step 4 — Footer segment `hub/core/footer/rate_limit.py`

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
Implement step 4 only, test first. Run format, pylint, pytest (fast unit set,
`-n auto`), mypy and lint-imports; all must pass. This step is one commit.
Do not register the segment yet (step 5).

## WHERE

- New: `src/mcp_coder/hub/core/footer/rate_limit.py`
- New: `tests/hub/core/footer/test_rate_limit.py`

## WHAT

```python
def render_rate_limit(snapshot: HubSnapshot) -> FooterItem: ...

RATE_LIMIT_SEGMENT = FooterSegment("rate_limit", 30, render_rate_limit)
```

Private helpers: `_hhmm(when) -> str` (local `HH:MM`, as `footer/basic.py`),
`_num(n) -> str` (`f"{n:,}".replace(",", " ")` → `3 120`),
`_resource_line(name, status, now) -> str`, `_stretch_line(factor, until) -> str`.

## HOW

- Imports: `COUNTED_RESOURCES`, `lowest_ratio`, `snapshot_status`,
  `stretch_factor` from `..rate_budget`; `IssueCacheSource` from
  `..sources.issue_cache` (M = `IssueCacheSource.interval`); `Attention`,
  `FooterItem`, `HubSnapshot` from `..model`; `FooterSegment` from `.base`.
- "now" is `snapshot.taken_at` (segments get only the snapshot).
- The segment is always shown (never returns `None`).

## ALGORITHM

```
status = snapshot_status(snapshot); now = snapshot.taken_at
low = lowest_ratio(status, now); factor = stretch_factor(status, now)
if low is not None: _, s = low
text = "GitHub unknown" if low is None
       else "GitHub budget reset" if s.reset_at <= now
       else f"GitHub budget low — polls paused until {_hhmm(s.reset_at)}" if factor is None
       else f"GitHub {_num(s.remaining)}/{_num(s.limit)} · resets {_hhmm(s.reset_at)}"
attention = RED if factor is None else YELLOW if factor == 4.0 else NONE
tooltip = "\n".join([_resource_line(n, (status or {}).get(n), now) for n in COUNTED_RESOURCES] + [_stretch_line(...)])
```

## DATA

Tooltip lines:

- `core: 3 120/5 000 · resets 14:32 · as of 2 min ago` (age = whole minutes of
  `now - observed_at`, at least 0); `graphql: unknown` when missing or
  `limit <= 0`; `core: budget reset` when `reset_at <= now` (the record is
  from before the reset, so its values and reset time are not shown; the
  policy treats it as full budget, factor 1).
- Stretch, with `m = IssueCacheSource.interval` in whole minutes (3):
  factor 1 → `polls every 3 min`; factor f → `polls every {m*f:g} min instead of 3`
  (e.g. `polls every 6 min instead of 3`); paused →
  `polls paused until 14:32`.

## Tests (write first) — `tests/hub/core/footer/test_rate_limit.py`

Snapshot: `make_snapshot(global_facts={RATE_LIMIT: Fact(status, NOW)}, taken_at=NOW)`;
statuses via a local `_status(remaining, limit=5000, reset_at=NOW + 30 min,
observed_at=NOW - 2 min)`; compare times with a local `_hhmm` like
`footer/test_basic.py`.

1. No fact, and `Fact({}, NOW)` → text `GitHub unknown`, `Attention.NONE`,
   tooltip has `core: unknown` and `graphql: unknown`.
2. Normal: core 3120/5000 → `GitHub 3 120/5 000 · resets HH:MM`, `NONE`.
3. Lower ratio decides: core 60 %, graphql 30 % → text uses graphql values and
   reset.
4. 30 % → `NONE`; 10 % → `YELLOW`.
5. 2 % → `GitHub budget low — polls paused until HH:MM`, `RED`.
6. Tooltip at 30 %: core line with `as of 2 min ago`, graphql line, and
   `polls every 6 min instead of 3`; at 1× `polls every 3 min`; paused
   `polls paused until HH:MM`.
7. Expired reset: core 2 % with `reset_at = NOW - 1 min` (only resource) →
   text `GitHub budget reset`, `Attention.NONE`; tooltip has `core: budget
   reset` and `polls every 3 min`; neither text nor tooltip contains `100`
   or the past reset time.
