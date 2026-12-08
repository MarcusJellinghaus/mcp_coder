# Step 4 — `watch.py`: event mode

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 4 only: tests first, then the
code. This step turns per-issue results into `EVENT:` lines for a *given* watched set; the changing
set (start read, rebuild, joins) is step 5. The event-mode decisions (repeat keys, `heartbeat` /
`waiting` due checks, texts) are step 3's pure helpers in `watch_epic.py`: `watch.py` only calls them.
`--issues` without `--epic` and single / all-builds mode must behave exactly as before (existing tests
unchanged). Run mypy, ruff and pytest (`extra_args=["-n", "auto"]`), `check_file_size`, format, and
make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch.py` (expected ~705 lines after this step, limit 750)
- New `tests/jenkins_tools/test_watch_epic_mode.py` (epic mode of `watch()`)

## WHAT

```python
def watch(client, options, sleep=..., now=..., github=None, utcnow=..., issues=None,
          log_cache=None, epic: Epic | None = None) -> str:
```

Imports from `watch_epic`: `Epic`, `fresh`, `report`, `event_line`, `heartbeat_key`, `waiting_key`,
`waiting_detail`.

Inside `watch()`:

```python
def suffix() -> str:                      # "; listed HH:MM:SS" or "" (today's rule in result())
def event(name: str, entry: Entry, detail: str = "", before: str | None = None) -> None:
    """Print `before`, then event_line(name, entry, detail) + suffix()."""
def newest(entry: Entry) -> int | None:   # number of the entry's newest build in `latest`
def result(name, detail="", hit=(), before: str | None = None) -> str | None:
```

- `result()`: `hit = list(hit)`. Epic mode with entries → `for entry in report(epic, name, hit, newest):
  event(name, entry, detail, before)`; return `None`. `report()` adds `your-turn` / `done` entries to
  `epic.left` whether or not their event is printed, so a rejoined entry back at the same human label
  still leaves. Otherwise as today, printing `before` just before the `RESULT:` line.
- `finish()`: passes the `next:` line as `before=` instead of printing it itself (list-mode output unchanged).
- Callers that `return result(...)` / `return finish(...)` directly become
  `ended = ...; if ended is not None: return ended`: start-check `problem`, `problem` in `poll`,
  `stalled`, the `IDLE_MINUTES` timeout block at the end of `poll`, and the `--since` `unresolved`
  result. In epic mode `result("unresolved", …)` returns `None`: the `--since` branch then goes on as
  without findings (`start = last_active = now()`, the entries' timers reset) instead of returning.
- `stalled_build` returns `list[BuildInfo]`: every running build over `--stall`, each build at most
  once (a local `set` of reported builds); in list mode it stops at the first (`if epic is None: break`),
  so the log downloads stay as today. `poll` reports each: the "no new log output" line, `inspect`,
  `result("stalled", hit=[owner])`.
- Main loop, epic mode:
  - no `unwatched` result (the per-entry `missing_note` from `read_repo` stays);
  - no global `heartbeat` / `idle` result; instead per running build with an owner:
    `key = heartbeat_key(build, utcnow(), options.report)`; if `key` and `fresh(owner, key)`:
    `still …` line, `inspect(build)`, `event("heartbeat", owner)`.
- `poll`, after `stuck(entry, repo, current)` (epic mode):

  ```python
  key = waiting_key(entry, utcnow(), options.idle)
  if key is not None:
      try:
          job_builds = client.get_recent_builds(
              limit=options.limit, path=options.job, name_pattern=None
          )
      except JenkinsError:
          job_builds = None  # no event, key unstored: the next check tries again
      if job_builds is not None and fresh(entry, key):
          event("waiting", entry,
                waiting_detail(entry, len(running(current)), len(running(job_builds))))
  ```

  Only the extra listing is wrapped. A failed extra listing skips the `waiting` event and the poll
  goes on: later entries' `check_labels` / `stuck`, the `stalled` report, the `IDLE_MINUTES` block (and,
  from step 5, `apply_rebuild()`). It is not a failed poll: `failing_since` is untouched, so it never
  leads to `RESULT: jenkins-error`.
- Name clash: `read_repo` has a local `fresh = [e for e in repo.entries ...]`; rename it to `readable`
  so the module-level `fresh` import from `watch_epic` is not shadowed (pylint W0621).

## ALGORITHM (result in epic mode)

```
hit = list(hit)
if epic is not None and hit:
    for entry in report(epic, name, hit, newest): event(name, entry, detail, before)
    return None                                   # event() appends suffix() itself
if before: say(before); say(f"RESULT: {name}{named(hit)}{detail}{suffix()}"); return name
```

## DATA

- Event line: `[HH:MM:SS] EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS`, e.g.
  `EVENT: stuck 1650 status-06:implementing (no build running, label is stuck); listed 10:02:15`.
- `watch()` still returns `str` (it only returns on `RESULT:`).

## Tests (first) — `tests/jenkins_tools/test_watch_epic_mode.py`

Helpers (reuse `FakeClock`, `build`, `client_listing`, `label_log` from `test_watch.py`, and the
`owned` / `issue` style of `test_watch_list.py`):
- `class Stop(Exception)`; a sleep that advances the `FakeClock` and raises `Stop` after N calls;
- `run_epic(...)` builds `Epic`, `Repo`s whose `read` is a fake returning the reads and setting
  `repo.last = IssueReads(reads, cached, clock.utc())`; **in this step** it pre-fills the watched set by
  calling `repo.read()` and `watch_epic.rebuild(...)` before `watch()` (step 5 removes these two lines);
  then `pytest.raises(Stop)` around `watch(..., issues=..., epic=epic)` and return the output.

Cases (the helpers' own cases are step 3's, in `test_watch_epic.py`):
- `your-turn` prints `next:` then `EVENT: your-turn <entry> <label>; listed …`, no `RESULT:`, the watch
  goes on, the entry is in `epic.left`;
- the same state is not printed again on later reads; a new failing build gives a second `problem`;
- `problem` of two entries in one poll → two `EVENT:` lines;
- two stalled builds → two `stalled` events, each once;
- `heartbeat`: a build older than `--report` → one event per interval, timed from `BuildInfo.timestamp`;
- `waiting`: pickup label without a build, after `--idle` → one event with both running counts;
  the extra listing is called with `name_pattern=None`; not repeated; the same pickup label waited at
  again later (new `status_first_seen_at`) → a second event;
- `waiting` with a failing extra listing: the extra listing raises `JenkinsError` → no `waiting` event,
  no `Jenkins error` line, and the same poll still prints a later entry's event (e.g. a second entry's
  `stalled` or `your-turn`); the next check prints the `waiting` event; the extra listing failing for
  more than `JENKINS_ERROR_MINUTES` while the main listing works → no `RESULT: jenkins-error`;
- no `RESULT: idle` / `RESULT: heartbeat` / `RESULT: unwatched` in epic mode;
- `jenkins-error` still ends with `RESULT: jenkins-error`.
