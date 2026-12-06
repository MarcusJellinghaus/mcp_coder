# Step 3 — Fact source `hub/core/sources/rate_limit.py`

## LLM prompt

Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
Implement step 3 only, test first. Run format, pylint, pytest (fast unit set,
`-n auto`), mypy and lint-imports; all must pass. This step is one commit.
Do not register the source yet (step 5).

## WHERE

- New: `src/mcp_coder/hub/core/sources/rate_limit.py`
- New: `tests/hub/core/sources/test_rate_limit.py`

## WHAT

```python
SOURCE_NAME = "rate_limit"

class RateLimitSource:
    """Copies MW3's in-process budget record into ``RATE_LIMIT``; no network call."""

    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=15)
    after: tuple[str, ...] = ()

    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None: ...
    def enabled(self, settings: Settings) -> bool: ...   # always True
    def poll(self, ctx: PollContext) -> SourceResult: ...
```

## HOW

- Imports: `get_rate_limit_status` from `mcp_coder.mcp_workspace_github`;
  `RATE_LIMIT`, `COUNTED_RESOURCES`, `stretch_factor`, `utc_now` from
  `..rate_budget`; `Fact` from `..model`; `SourceResult` from `..results`;
  `Settings` from `..settings`; `PollContext` from `.base`.
- `logger = logging.getLogger(__name__)`.
- `cost="local"`: MW3 keeps the values from the last responses, the source makes
  no GitHub call (module docstring says so).
- `self._factor: float | None = 1.0` remembers the last factor (a source never
  runs concurrently with itself, so no lock).

## ALGORITHM

```
now = self._clock()
status = get_rate_limit_status()
kept = {name: status[name] for name in COUNTED_RESOURCES if name in status}
factor = stretch_factor(kept, now)
if factor != self._factor: logger.info(<one line: "paused until reset" or f"{factor:g}x">); self._factor = factor
return SourceResult(global_facts={RATE_LIMIT: Fact(kept, now)})
```

## DATA

`SourceResult.global_facts == {RATE_LIMIT: Fact(value={"core": ..., "graphql": ...}, fetched_at=poll time)}`;
the value is `{}` before any GitHub call.

## Tests (write first) — `tests/hub/core/sources/test_rate_limit.py`

Monkeypatch `mcp_coder.hub.core.sources.rate_limit.get_rate_limit_status` to
return a scripted mapping. Build `PollContext(repos=make_registry("repo"),
settings=Settings({}), snapshot=make_snapshot(), active_keys=frozenset(),
full=False)`. Use `FakeClock` and `NOW` from `tests.hub.conftest`.

1. Attributes: `cost == "local"`, `interval == timedelta(seconds=15)`,
   `after == ()`, `enabled(Settings({}))` is `True`.
2. Allowlist: record with `core`, `graphql`, `search` → fact value has only
   `core` and `graphql`.
3. `fetched_at` is the poll time: `observed_at = NOW - 10 min`, clock at `NOW` →
   `fact.fetched_at == NOW`.
4. Empty record → `Fact({}, NOW)`.
5. Factor-change log (`caplog` at INFO, logger
   `mcp_coder.hub.core.sources.rate_limit`): polls at 60 %, 30 %, 30 %, 2 %, 2 %,
   60 % → exactly 3 INFO lines (1×→2×, 2×→pause, pause→1×); the first 60 % poll
   logs nothing.
