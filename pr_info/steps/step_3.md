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
FIRST_READ_TRIES = 2
"""Attempts of the read from offset 0 per build per hub run; then the build is skipped."""

BuildKey = tuple[str, int]
"""(job path, build number)."""

@dataclass(frozen=True)
class LogTail:
    """Last console lines of a running build, and since when its log is quiet."""
    number: int
    lines: tuple[str, ...]
    """Last ``TAIL_LINES`` lines, each cut at ``TAIL_WIDTH`` characters; not scrubbed."""
    quiet_since: datetime | None
    """When the log last grew; set only once the last completed check found no
    growth for ``quiet_after`` and that check did not fail."""

@dataclass
class _Progress:
    offset: int
    grown_at: datetime
    lines: deque[str]  # maxlen=TAIL_LINES
    failed: bool = False
    """The last check of this build raised ``JenkinsError``."""

class LogGrowth:
    def __init__(self, quiet_after: timedelta = QUIET_AFTER) -> None: ...
    def update(
        self, client: JenkinsClient, builds: Iterable[BuildInfo], now: datetime
    ) -> dict[BuildKey, LogTail]: ...
    def _read(self, client: JenkinsClient, build: BuildInfo, now: datetime) -> None: ...
```

## HOW

- `update` is the only entry point; the caller passes the running builds to check (step 4 filters them). The source never runs concurrently with itself: no lock.
- `_read` catches `JenkinsError` only: one `logger.warning` with job path, number and error. Offset, `grown_at` and tail stay unchanged; an existing `_Progress` gets `failed = True` (cleared by the next successful read), so a build whose checks fail is never reported quiet.
- A failed read from offset 0 (no `_Progress` yet, e.g. a timeout on a huge log) counts in `self._first_failures[key]`. After `FIRST_READ_TRIES` failed attempts the build is skipped for the rest of the hub run: no request, no tail, never flagged. So a full-log read is attempted at most `FIRST_READ_TRIES` times per build per hub run, and completes at most once.
- Quiet is judged at the last completed check (`self._last_check`, set when a due check finishes), not at the poll's `now`: checks slip by up to one poll interval each, so judging at `now` would flag a build whose growth the next check is about to see.

## ALGORITHM

```
update(client, builds, now):
    builds = list(builds); keys = {(b.job_path, b.number) for b in builds}
    self._state = {k: p for k, p in self._state.items() if k in keys}      # drop ended builds
    self._first_failures = {k: n for k, n in self._first_failures.items() if k in keys}
    if self._next_check is None or now >= self._next_check:
        self._next_check = now + CHECK_EVERY
        for b in builds: self._read(client, b, now)
        self._last_check = now
    return {k: LogTail(k[1], tuple(p.lines), p.grown_at if self._quiet(p) else None)
            for k, p in self._state.items()}

_quiet(p):
    return not p.failed and self._last_check - p.grown_at >= quiet_after

_read(client, build, now):
    progress = state.get(key)
    if progress is None and first_failures.get(key, 0) >= FIRST_READ_TRIES: return   # skipped
    start = progress.offset if progress else 0
    try: text, size, _ = client.get_console_progress(job_path, number, start)
    except JenkinsError: warn; if progress: progress.failed = True
                         else: first_failures[key] += 1; return
    if progress is None: state[key] = progress = _Progress(size, now, deque(maxlen=TAIL_LINES))  # first sight = growth
    elif size != progress.offset: progress.offset, progress.grown_at = size, now
    progress.failed = False
    progress.lines.extend(line[:TAIL_WIDTH] for line in text.splitlines())
```

## DATA

`dict[BuildKey, LogTail]` for every build in the state (read successfully at least once and still passed in).

## Tests (fake client with scripted `(text, size, more)` per call; explicit `now` values)

- First update reads with `start=0`; the next due check uses the returned size as `start` (never 0 again).
- Throttle: an update before `CHECK_EVERY` elapsed sends no request but still returns the tails.
- Growing: size changes each check → `quiet_since` stays `None`.
- Quiet: size unchanged for `QUIET_AFTER` → `quiet_since` = time of the last growth; a custom `quiet_after` is honoured.
- Recovered: a quiet build whose size changes → `quiet_since` back to `None`.
- Tail: keeps the last 20 lines across increments; a 300-character line is cut to 200.
- Error: a `JenkinsError` leaves offset and tail unchanged and logs one warning; other builds are still read.
- Slipped checks: updates every `CHECK_EVERY` + 10 s (each one a due check); the size grows only at the 12th check after the last growth. An update at `grown_at + QUIET_AFTER` that is not a due check (before the 12th check) returns `quiet_since` `None`; the 12th check sees the growth and it stays `None`.
- Failing checks: after one successful read, every later read raises `JenkinsError` for 60+ min (checks each `CHECK_EVERY`) → `quiet_since` stays `None`; a later successful read with unchanged size clears `failed`, and the build is quiet again once the last completed check is `quiet_after` past `grown_at`.
- Failing first read: the read from offset 0 raises on `FIRST_READ_TRIES` checks → no tail returned; later due checks send no request for that build (at most `FIRST_READ_TRIES` requests with `start=0`); one failure followed by a success reads from 0 once more and then tracks the build normally.
- Pruning: a build not passed any more is dropped and no longer returned.
