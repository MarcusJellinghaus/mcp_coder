# Step 3 — Watcher: `--since`, look-back hook, `; listed HH:MM:SS`

See [summary.md](./summary.md) for the overall design. Step 1 provides `look_back()`;
step 2 moved the watcher's command-line and client-setup helpers into
`tools/jenkins_watch_since.py`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement only
> this step: write the tests first, then the watcher changes. Run pylint, pytest (fast unit
> tests) and mypy as described in `.claude/CLAUDE.md`; all must pass. Check the file sizes,
> format, then make one commit.

## WHERE

- `tools/jenkins_watch.py`
- `tools/jenkins_watch_since.py`: `since_arg`
- `tests/tools/test_jenkins_watch.py`: argparse tests, `unresolved` in the exit-code test,
  existing all-builds `RESULT:` assertions
- `tests/tools/test_jenkins_watch_since.py`: `watch()`-level tests

## WHAT

```python
from datetime import UTC, datetime, time as clock_time   # `time` is the time module here
from jenkins_watch_since import LOOK_BACK_LIMIT, look_back, since_arg, ...  # extend step 2's import

# in tools/jenkins_watch_since.py, next to the helpers moved in step 2:
def since_arg(value: str) -> float | clock_time:
    """--since: a clock time HH:MM[:SS] (local), else positive minutes."""
    return clock_time.fromisoformat(value) if ":" in value else positive_float(value)

@dataclass(frozen=True)
class Options:
    ...
    since: float | clock_time | None = None

def watch(client, options, sleep=..., now=..., github=None,
          utcnow: Callable[[], datetime] = lambda: datetime.now(UTC)) -> str: ...
```

`since_arg` raising `ValueError` → argparse reports "invalid since_arg value" and exits 2.
A probe confirmed this for `25:00`. `since_arg` uses `positive_float` from wherever step 2
left it (`jenkins_watch_since.py`, or `jenkins_watch_output.py` if #1519 had already moved
it there).

## HOW

- argparse: `--since`, `type=since_arg`, `metavar="MINUTES|HH:MM[:SS]"`. Help: all builds
  only; first reports each issue's unresolved failure from the last MINUTES or since the
  local clock time, then watches; replaces the initial check, also with `--watch-only`.
  After parsing:
  `if args.since is not None and (args.issue is not None or args.list or args.inspect is not None): parser.error("--since works only when watching all builds (no --issue, --list or --inspect)")`.
  Pass `since=args.since` into `Options`.
- `watch()`:
  - `listed: datetime | None = None` before `list_builds`.
  - `list_builds(limit: int | None = None)`: reads `asked = utcnow()` **before** calling
    `client.get_recent_builds(limit=limit or options.limit, ...)`; only when the call
    returns (no `JenkinsError`) sets `listed = asked`. A build that finishes while the
    listing request runs therefore ends after `listed`, so a `--since <listed>` restart
    still finds it.
  - `result(name, detail)`: when `options.issue is None and listed is not None`, appends
    `f"; listed {listed.astimezone():%H:%M:%S}"` after `detail`. This covers #1513's
    all-builds `your-turn … ; #<n> <name>` too (it goes through `result()`).
  - Initial listing: `previous = list_builds(LOOK_BACK_LIMIT if options.since is not None else None)`.
  - Replace #1513's first-check condition with an `if options.since is not None:` branch
    before it (the existing check becomes the `elif`).
- Line budget: run `check_file_size`; `tools/jenkins_watch.py` must be at most 600 lines
  (step 2 freed about 60 lines; this step adds about 35).

## ALGORITHM (start of `watch()`)

```
previous = list_builds(LOOK_BACK_LIMIT if options.since is not None else None)
stalled_build(previous); say each running build            # unchanged
if options.since is not None:
    lines, found = look_back(previous, options.since, utcnow(), client.get_console_output, labels, PROBLEM_STATUSES)
    for line in lines: say(line)
    if found: return result("unresolved", f" {found}")
    start = last_active = now()                             # --idle / --report start after the look-back
elif not options.watch_only and previous and not running(previous): ...  # #1513's first check, unchanged
```

## DATA

- New result name `"unresolved"` (exit 0; only `jenkins-error` exits 3).
- All-builds `RESULT:` line: `RESULT: <name>[ <detail>]; listed HH:MM:SS`, e.g.
  `RESULT: unresolved 2; listed 14:32:10`. Issue-mode lines are unchanged.

## Tests

`tests/tools/test_jenkins_watch.py`:
- `--since 30`, `--since 14:32`, `--since 14:32:10` → accepted; `watch` monkeypatched to
  capture `options.since` (`30.0`, `time(14, 32)`, `time(14, 32, 10)`).
- `--since 0`, `--since abc`, `--since 25:00` → `SystemExit` 2.
- `--since 30` with `--issue 43`, with `--list`, with `--inspect 7 --job A/Executor` →
  `SystemExit` 2.
- Add `"unresolved"` to `test_every_watch_result_exits_0`.
- Existing assertions on the end of an all-builds `RESULT:` line (e.g.
  `out.rstrip().endswith("RESULT: problem")`) → match `; listed \d\d:\d\d:\d\d` at the end,
  or check with `in`.

`tests/tools/test_jenkins_watch_since.py` (import `jenkins_watch` the same way). Add a small
fake clock whose `utc()` returns `BASE + timedelta(seconds=self.now)`, so that the wall
clock moves with the monotonic one, and a `run_watch(client, tmp_path, since=..., limit=30,
watch_only=False, idle=5, report=120)` helper that passes `now=clock.time`,
`sleep=clock.sleep`, `utcnow=clock.utc`:
- Two issues, both failed → returns `"unresolved"`; the last line is
  `RESULT: unresolved 2; listed <BASE local HH:MM:SS>`; one finding line per issue.
- The first `get_recent_builds` call has `limit=100` with `--limit 30`; the later polls
  use `limit=30`.
- A running build skipped by the look-back fails in the next poll → `"problem"`.
- Nothing found → summary line, keeps watching → `"idle"` with `; listed …`.
- Timers reset, `--idle`: the download side effect advances the clock by 10 min (idle 5) →
  more than one listing happens before `idle`.
- Timers reset, `--report`: one issue's newest build succeeded (its log is downloaded),
  another build runs; the download side effect advances the clock by more than `--report`
  (e.g. 130 min with report 120, idle large enough not to fire) → the result at the first
  loop check is not `heartbeat`: at least one more listing happens after the look-back
  before the watch ends.
- `watch_only=True` with `since` → still `"unresolved"`.
- All-builds `problem` without `--since` → the line ends with `; listed <time of that listing>`.
- `jenkins-error`: the first listing succeeds, then every poll raises `JenkinsError` →
  `listed` = the time of the first listing, not of a later failed one.
- Build finishes during the listing call: the `get_recent_builds` side effect advances the
  clock by 30 s and returns build X as `running`; every later poll raises `JenkinsError` →
  `jenkins-error` with `listed` = the clock *before* that call. Restart: a second
  `run_watch` with `since` = that `listed` parsed by `since_arg`, whose listing shows X
  `failure` with an end 10 s after the first call started → `"unresolved"`, X reported.
