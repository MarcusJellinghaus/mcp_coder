# Step 1 — `tools/jenkins_watch_since.py`: the look-back (pure)

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Check the
> precondition first. Implement only this step: write the tests first, then the module.
> Run pylint, pytest (fast unit tests) and mypy as described in `.claude/CLAUDE.md`; all
> must pass. Format, then make one commit.

## Precondition

All of these must hold:
- `tools/jenkins_watch_labels.py` exists and defines `command_section`, `scan_log`,
  `label_change`, `new_label`, `build_end` and `load_labels` (#1513);
- `tools/jenkins_watch.py` imports from `jenkins_watch_labels`;
- `tools/jenkins_watch_follow.py` exists (#1519).

If any of them fails, write one line to `pr_info/.blocked.txt` naming what is missing
(e.g. `#1513 not merged: tools/jenkins_watch_labels.py missing`) and stop.

## WHERE

- `tools/jenkins_watch_since.py` (new)
- `tests/tools/test_jenkins_watch_since.py` (new)

## WHAT

```python
GROUP_NAME = re.compile(r"^(?P<repo>.+?) - #(?P<issue>\d+) - .+ - #\d+$")
LOOK_BACK_LIMIT = 100                       # one listing; above 100 the client uses allBuilds
TRUNCATION_MARGIN = timedelta(hours=3)      # a long build started this early may end in the window
NEVER_RAN = frozenset({"not_built", "unknown"})

def look_back(
    builds: list[BuildInfo],
    since: float | time,                    # minutes, or a local clock time
    utc_now: datetime,                      # timezone-aware UTC
    download: Callable[[str, int], str],    # (job_path, number) -> console log; raises JenkinsError
    labels: Labels,                         # #1513's load_labels() result
    problem_statuses: frozenset[str],
) -> tuple[list[str], int]: ...

def _window_start(since: float | time, utc_now: datetime) -> datetime: ...
def _in_window(build: BuildInfo, start: datetime) -> bool: ...
def _log_label(text: str) -> str | None: ...
```

## HOW

- Module docstring: what the look-back does and why it is pure (the watcher prints).
- Sibling import, as in `tools/jenkins_watch.py`:
  ```python
  # Sibling script in tools/; resolved at runtime via sys.path[0].
  from jenkins_watch_labels import (  # type: ignore[import-not-found]  # pylint: disable=import-error
      Labels, build_end, command_section, label_change, new_label, scan_log,
  )
  ```
  Never import `jenkins_watch` (circular). `BuildInfo` and `JenkinsError` come from
  `mcp_coder.utils.jenkins_operations`.
- The sibling's results are `Any` → assign them to annotated locals (mypy
  `no-any-return`), e.g. `end: datetime | None = build_end(build)`.
- Tests: put `tools/` on `sys.path` as `tests/tools/test_jenkins_watch.py` does, then
  `jenkins_watch_since = importlib.import_module("jenkins_watch_since")`. Use the real
  `load_labels()` from `jenkins_watch_labels`. Pick a failure label with
  `next(n for n, e in labels.workflow.items() if e.get("failure"))`, and a non-failure label
  such as `status-07:code-review`.

## ALGORITHM

```
_window_start: time → local = utc_now.astimezone(); s = local.replace(h, m, s, µs=0);
               s - 1 day if s > local else s;   minutes → utc_now - timedelta(minutes=since)
_in_window:    end = build_end(b); return end is None or end >= start
_log_label:    section = command_section(text); matches = scan_log(text, *section) if section else scan_log(text)
               change = label_change(matches); return new_label(change) if change else None
look_back:     start = _window_start(...); lines = [truncation warning if len(builds) >= LIMIT and
                 (_in_window(oldest) or oldest.timestamp > start - MARGIN)]
               groups = {(repo, issue): [b ...]} for b matching GROUP_NAME, not in NEVER_RAN, _in_window
               for each group: bs = sorted by timestamp desc; newest = bs[0]
                 running → skip; status in problem_statuses → finding(status)
                 else walk bs: try download → except JenkinsError: lines += "log unreadable"; break
                   label = _log_label(log); if label: finding(label) if failure label; break
               note if any running b with display_name == f"#{b.number}"
               return lines + (finding lines or [summary line]), len(findings)
```

## DATA

Returned lines (no timestamp; the watcher's `say()` adds it):
- `look-back: listing hit 100 builds, oldest started HH:MM; earlier builds in the window may be missing`
- `log unreadable: <job_path> #<n> <display_name>`
- `note: <k> unnamed running build(s), e.g. waiting for an agent; an old failure they retry may be reported`
- one finding line per group:
  `unresolved <repo> #<issue>: <job_path> #<n> <status>` or `… #<n> label <label>`
- otherwise: `no unresolved failures since HH:MM:SS (<k> issues checked)`; local time,
  `<k>` = number of groups.

Order: warning, unreadable lines, note, then the finding lines or the summary line.
Process the groups newest-first (by their newest build's timestamp), so the output is
deterministic. Return value: `(lines, number_of_findings)`.

## Tests (`tests/tools/test_jenkins_watch_since.py`)

Own builder, e.g.
`b(number, status, issue=43, repo="mcp_coder", started=60, minutes=10, job="Windows-Agents/Executor", name=None)`
→ `timestamp = NOW - timedelta(minutes=started)`, `duration_ms = minutes * 60_000`, and
`None` for running/unknown. `NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)`. Each build
gets a distinct timestamp and duration. `download` = a dict lookup
`{(job, n): log}` that raises `JenkinsError` for missing keys, and records the calls it gets.

- Two issues: A's newest failed, B's runs → 1 finding for A; B skipped.
- Failure, then a newer success of the same issue (log without a label) → 0 findings.
- Failure of A, then success of B, nothing running → A reported.
- Newest success whose log ends on a failure label → reported as `label <label>`.
- Aborted newest → reported.
- `not_built` newest → the next-newest (failure) counts → reported.
- Started before the window, ended inside it → in the window (reported).
- Ended before the window → ignored.
- `since=time(14, 32, 10)` with `utc_now` built as `datetime(2026, 11, 30, 15, 0).astimezone()`
  (local 15:00 on any machine) → a build that ended at local 14:35 counts, one that ended
  at 14:30 doesn't. A clock time later than now → yesterday's.
- Names that don't match (`#7`, `mcp_coder - main - test`, `#8 skipped (venv rebuild)`) → ignored.
- Unnamed running build (`#9`) → note line.
- 100 builds, oldest inside the window → warning; 100 builds, oldest started 2 h before the
  window start → warning; 100 builds, oldest started 4 h before and ended before → no
  warning; 99 builds → no warning.
- Unreadable newest log → `log unreadable` line, no finding, no download of older builds.
- Label search: newest success without a label, the older build with a non-failure label,
  the oldest with a failure label → 0 findings; downloads stop after the second build.
- Older failure statuses don't count when the newest succeeded.
- Nothing found → the summary line names the window start and the number of issues.
- Finding line names the repo, the issue, the job path and the build number.
- Two findings → `found == 2`, finding lines last.
