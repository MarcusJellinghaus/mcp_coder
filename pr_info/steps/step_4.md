# Step 4 — `watch.py`: event mode

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 4 only: tests first, then the
code. This step turns per-issue results into `EVENT:` lines for a *given* watched set; the changing
set (start read, rebuild, joins) is step 5. `--issues` without `--epic` and single / all-builds mode must
behave exactly as before (existing tests unchanged). Run mypy, ruff and pytest
(`extra_args=["-n", "auto"]`), `check_file_size`, format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch.py`
- New `tests/jenkins_tools/test_watch_epic_mode.py` (epic mode of `watch()`)

## WHAT

```python
def watch(client, options, sleep=..., now=..., github=None, utcnow=..., issues=None,
          log_cache=None, epic: Epic | None = None) -> str:
```

Inside `watch()`:

```python
def suffix() -> str:                      # "; listed HH:MM:SS" or "" (today's rule in result())
def event(name: str, entry: Entry, detail: str = "", before: str | None = None) -> None:
    """Print `before`, then `EVENT: <name> <entry.name><detail><suffix()>`; your-turn / done → epic.left."""
def newest(entry: Entry) -> int | None:   # number of the entry's newest build in `latest`
def result(name, detail="", hit=(), before: str | None = None) -> str | None:
```

- `result()`: `hit = list(hit)`. Epic mode with entries → for each entry with
  `fresh(entry, (name, tuple(entry.shown or ()), newest(entry)))`: `event(name, entry, detail, before)`;
  return `None`. Otherwise as today, printing `before` just before the `RESULT:` line.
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
  - no global `heartbeat` / `idle` result; instead per running build of an entry:
    `k = (utcnow() - build.timestamp) // --report`; if `k >= 1` and
    `fresh(owner, ("heartbeat", build.number, k))`: `still …` line, `inspect(build)`,
    `event("heartbeat", owner)`.
- `poll`, after `stuck(entry, repo, current)` (epic mode): if `entry.wait_reason`, `entry.shown`,
  `utcnow() - entry.status_first_seen_at >= --idle` and the key
  `key = ("waiting", entry.shown[0], entry.status_first_seen_at)` is not in `entry.reported`:
  first one extra listing `client.get_recent_builds(limit=options.limit, path=options.job, name_pattern=None)`;
  only after it returned, `fresh(entry, key)` (records the key) and
  `event("waiting", entry, f" {label} ({entry.wait_reason}; running builds: epic {E}, executor job {X})")`
  with `E = len(running(current))`, `X = len(running(<extra listing>))`. A `JenkinsError` from the extra
  listing drops the poll with the key unstored, so the next poll tries again. The key holds the wait's
  start: `Entry.reported` lasts the whole run, so a sub-issue back at the same pickup label later (e.g. a
  retry label) gets a new `waiting` event.
- Name clash: `read_repo` has a local `fresh = [e for e in repo.entries ...]`; rename it to `readable`
  so the module-level `fresh` import from `watch_epic` is not shadowed (pylint W0621).

## ALGORITHM (result in epic mode)

```
hit = list(hit)
if epic is not None and hit:
    for entry in hit:
        if fresh(entry, (name, tuple(entry.shown or ()), newest(entry))): event(name, entry, detail, before)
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

Cases:
- `your-turn` prints `next:` then `EVENT: your-turn <entry> <label>; listed …`, no `RESULT:`, the watch goes on;
- the same state is not printed again on later reads; a new failing build gives a second `problem`;
- `problem` of two entries in one poll → two `EVENT:` lines;
- two stalled builds → two `stalled` events, each once;
- `heartbeat`: a build older than `--report` → one event per interval, timed from `BuildInfo.timestamp`;
- `waiting`: pickup label without a build, after `--idle` → one event with both running counts;
  the extra listing is called with `name_pattern=None`; not repeated; a `JenkinsError` from the extra
  listing prints no event and the next poll prints it; the same pickup label waited at again later
  (new `status_first_seen_at`) → a second event;
- no `RESULT: idle` / `RESULT: heartbeat` / `RESULT: unwatched` in epic mode;
- `jenkins-error` still ends with `RESULT: jenkins-error`.
