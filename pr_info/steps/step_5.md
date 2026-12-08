# Step 5 — Watch test harness: wall clock from `FakeClock`, reads carry `read_at`

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement step 5 only: a test-only refactor that
prepares the watch tests for step 6. `FakeClock` gets a wall clock, every watch test runner passes
`utcnow=clock.utc`, the GitHub fakes stamp `read_at`, and clients are set up explicitly. No source
change; every existing test must still pass with unchanged assertions (adjust only an assertion that
prints the wall-clock time, if any). Run format, pylint, mypy, pytest (fast unit set); commit once.

## WHERE

- `tests/jenkins_tools/test_watch.py` — `FakeClock`, `run_watch`, `client_listing`
- `tests/jenkins_tools/test_watch_github.py` — `run`, `FakeGitHub.read`
- `tests/jenkins_tools/test_watch_list.py` — `run`, `FakeReads.__call__`

## WHAT

```python
START = datetime(2026, 11, 26, tzinfo=UTC)  # build()'s start time

class FakeClock:
    """Monotonic and wall clock that only move when the watcher sleeps."""

    def __init__(self, base: datetime = START) -> None:
        self.now = 0.0
        self.base = base

    def utc(self) -> datetime:
        """Wall clock: base plus the seconds slept, timezone-aware."""
        return self.base + timedelta(seconds=self.now)
```

- `run_watch` (test_watch.py) and `run` (test_watch_github.py): pass `utcnow=clock.utc`.
- `run` (test_watch_list.py): replace `utcnow=lambda: BUILD_END + timedelta(minutes=5)` by
  `utcnow=clock.utc`; the list tests create `FakeClock(base=BUILD_END + timedelta(minutes=5))` so the
  start time stays what it was (put that in a small `list_clock()` helper, or give `run` the clock as
  today and build it with that base in each test).
- `FakeGitHub.read` / `FakeReads.__call__`: return reads stamped with the read time:
  `dataclasses.replace(read, read_at=self.clock.utc())` for each `IssueRead` (leave `None` entries and
  exceptions as they are).
- `client_listing`: change the bare `MagicMock()` (`tests/jenkins_tools/test_watch.py:76`) to
  `MagicMock(spec=JenkinsClient)`, as the issue's explicit client setup requires; `get_recent_builds`
  and `get_console_output` stay set explicitly. Any test that relies on an unset client method's
  `MagicMock` return value gets that method set explicitly.

## HOW

- Behaviour-neutral: the watch does not use `read_at` yet, and `utcnow` today only feeds
  `; listed` and `--since`.
- `FakeClock` stays in `test_watch.py`; `test_watch_since.py` keeps its own `WatchClock`.

## ALGORITHM

None (test plumbing).

## DATA

`FakeClock.utc() -> datetime` (aware); `FakeClock.base`.
