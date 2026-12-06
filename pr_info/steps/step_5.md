# Step 5 — Registration and engine tests

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
Implement step 5 only, test first. Run format, pylint, pytest (fast unit set,
`-n auto`), mypy, lint-imports and tach; all must pass. This step is one commit.

## WHERE

- `src/mcp_coder/hub/core/app.py`
- `src/mcp_coder/hub/core/sources/__init__.py`
- `src/mcp_coder/hub/core/footer/__init__.py`
- `tests/hub/core/test_app.py`
- `tests/hub/core/footer/test_basic.py`
- `tests/hub/core/test_engine_policy.py`

## WHAT / HOW

- `app.py`: `from .engine import HubEngine, RegistryProvider` (drop
  `DefaultIntervalPolicy`); `from .rate_budget import BudgetIntervalPolicy`;
  `interval_policy=BudgetIntervalPolicy()`. Engine and scheduler unchanged.
- `sources/__init__.py`:
  `SOURCES: list[FactSource] = [IssueCacheSource(), SessionsSource(), RateLimitSource()]`.
- `footer/__init__.py`:
  `SEGMENTS: list[FooterSegment] = [LAST_FETCH, ENGINE_STATE, RATE_LIMIT_SEGMENT]`.

## Tests (write / update first)

Registry tests:

- `test_app.py::test_sources_are_registered` →
  `[IssueCacheSource, SessionsSource, RateLimitSource]`.
- `footer/test_basic.py::test_segments_registered_in_order` →
  `[LAST_FETCH, ENGINE_STATE, RATE_LIMIT_SEGMENT]`, ids
  `["last_fetch", "engine_state", "rate_limit"]`.
- `footer/test_basic.py::test_fake_segment_appears_in_snapshot_footer` needs no
  change (it checks items 0 and 1; the new segment renders after them).

Policy wiring test in `test_app.py` (fails if `app.py` still passes
`DefaultIntervalPolicy()`):

- `test_build_engine_pauses_github_sources_on_low_budget`: `build_engine` uses
  the real clock, so the status is relative to it:
  `status = RateLimitStatus(5000, 100, 4900, datetime.now(UTC) + timedelta(hours=1), datetime.now(UTC))`
  (2 %). Monkeypatch `sources.SOURCES` to
  `[FakeSource("budget", result=SourceResult(global_facts={RATE_LIMIT: Fact({"core": status}, datetime.now(UTC))})), gh := FakeSource("gh", cost="github")]`;
  build with `settings_path=tmp_path / "hub.json"` and
  `registry_provider=lambda: (make_registry("repo"), None)`.
  ```
  try:
      engine.start(); wait_for(RATE_LIMIT in engine.snapshot.global_facts and gh.polls == 1)
      engine.tick(); engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
      assert engine.snapshot.sources["gh"].next_due is None   # DefaultIntervalPolicy: last_started + 1 min
  finally:
      engine.stop()
  ```

Engine tests appended to `tests/hub/core/test_engine_policy.py` (reuse
`engine_factory`, `FakeClock`, `FakeSource`, `NOW`, `MINUTE`, `_republish`,
`wait_for`). Build the engine directly (not `_start`, which makes its own clock):
`clock = FakeClock(); engine = engine_factory(sources=[...], clock=clock,
interval_policy=BudgetIntervalPolicy(clock=clock)); engine.start()`.
`budget = FakeSource("budget", result=SourceResult(global_facts={RATE_LIMIT:
Fact({"core": status}, NOW)}))` (local) stands in for the rate-limit source and
keeps reporting the same record, as MW3 does while no GitHub call runs.

1. `test_budget_pause_skips_followers_allows_refresh_and_ends_after_reset`:
   status 2 % (100/5000), `reset_at = NOW + 10 min`; sources `budget`,
   `gh` (github), `lead` (local), `follow` (github, `after=("lead",)`).
   ```
   start; wait_for(RATE_LIMIT in engine.snapshot.global_facts and gh.polls == 1)
   clock.advance(2 min); engine.tick(); sleep 0.1 → gh.polls == 1; _republish → sources["gh"].next_due is None
   base = follow.polls; engine.refresh("lead").result(5) is DONE; sleep 0.1 → follow.polls == base
   engine.refresh("gh").result(5) is DONE → gh.polls == 2
   clock.advance(9 min)  # past reset_at, record unchanged
   engine.tick(); wait_for(gh.polls == 3)
   ```
2. `test_budget_stretches_github_and_keeps_local`: status 30 % (1500/5000);
   sources `budget` (local, 1 min) and `gh` (github, 1 min).
   ```
   start; wait_for(RATE_LIMIT in snapshot and gh.polls == 1)
   engine.tick(); snap = _republish(engine)
   snap.sources["gh"].next_due == NOW + 2 * MINUTE
   snap.sources["budget"].next_due == NOW + MINUTE
   ```

## DATA

No new data structures.
