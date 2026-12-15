# Step 3 — `log_growth.py` helper

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only. Write the tests first, then the code. One commit: tests and implementation of this step. Do not wire the helper into `JenkinsSource` yet (step 4).

## WHERE

- New `src/mcp_coder/hub/core/sources/log_growth.py` (imports only `jenkins_operations` and the stdlib; never `jenkins_tools`)
- New `tests/hub/core/sources/test_log_growth.py`

## WHAT

```python
CHECK_EVERY = timedelta(minutes=5)
"""How often running builds' logs are checked for growth."""
QUIET_AFTER = timedelta(minutes=60)
"""Default time without log growth after which a build counts as quiet."""
TAIL_LINES = 20
TAIL_WIDTH = 200

BuildKey = tuple[str, int]
"""(job path, build number)."""

@dataclass(frozen=True)
class LogTail:
    """Last console lines of a running build, and since when its log is quiet."""
    number: int
    lines: tuple[str, ...]
    """Last ``TAIL_LINES`` lines, each cut at ``TAIL_WIDTH`` characters; not scrubbed."""
    quiet_since: datetime | None
    """When the log last grew; set only once it has not grown for ``quiet_after``."""

@dataclass
class _Progress:
    offset: int
    grown_at: datetime
    lines: deque[str]  # maxlen=TAIL_LINES

class LogGrowth:
    def __init__(self, quiet_after: timedelta = QUIET_AFTER) -> None: ...
    def update(
        self, client: JenkinsClient, builds: Iterable[BuildInfo], now: datetime
    ) -> dict[BuildKey, LogTail]: ...
    def _read(self, client: JenkinsClient, build: BuildInfo, now: datetime) -> None: ...
```

## HOW

- `update` is the only entry point; the caller passes the running builds to check (step 4 filters them). The source never runs concurrently with itself: no lock.
- `_read` catches `JenkinsError` only: one `logger.warning` with job path, number and error; state unchanged.

## ALGORITHM

```
update(client, builds, now):
    builds = list(builds); keys = {(b.job_path, b.number) for b in builds}
    self._state = {k: p for k, p in self._state.items() if k in keys}      # drop ended builds
    if self._next_check is None or now >= self._next_check:
        self._next_check = now + CHECK_EVERY; for b in builds: self._read(client, b, now)
    return {k: LogTail(k[1], tuple(p.lines), p.grown_at if now - p.grown_at >= quiet_after else None)
            for k, p in self._state.items()}

_read(client, build, now):
    progress = state.get(key); start = progress.offset if progress else 0
    text, size, _ = client.get_console_progress(job_path, number, start)  # JenkinsError → warn, return
    if progress is None: state[key] = progress = _Progress(size, now, deque(maxlen=TAIL_LINES))  # first sight = growth
    elif size != progress.offset: progress.offset, progress.grown_at = size, now
    progress.lines.extend(line[:TAIL_WIDTH] for line in text.splitlines())
```

## DATA

`dict[BuildKey, LogTail]` for every build in the state (checked at least once and still passed in).

## Tests (fake client with scripted `(text, size, more)` per call; explicit `now` values)

- First update reads with `start=0`; the next due check uses the returned size as `start` (never 0 again).
- Throttle: an update before `CHECK_EVERY` elapsed sends no request but still returns the tails.
- Growing: size changes each check → `quiet_since` stays `None`.
- Quiet: size unchanged for `QUIET_AFTER` → `quiet_since` = time of the last growth; a custom `quiet_after` is honoured.
- Recovered: a quiet build whose size changes → `quiet_since` back to `None`.
- Tail: keeps the last 20 lines across increments; a 300-character line is cut to 200.
- Error: a `JenkinsError` leaves the state unchanged and logs one warning; other builds are still read.
- Pruning: a build not passed any more is dropped and no longer returned.
