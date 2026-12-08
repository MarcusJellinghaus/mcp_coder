# Step 6 — Wire `stuck_check` into the watch; rewrite the stuck tests

## LLM prompt

Read `pr_info/steps/summary.md` (behaviour change, design changes 3, 4, 7) and this file. Implement
step 6 only: in `watch.py` set `Entry.status_first_seen_at`, run `stuck_check` after the label check
in `poll()`, print the waiting line on change, exclude waiting pickups from the `--idle` gate, skip
listed bot labels in the 10-min loop, rename `COORDINATOR_IDLE_MINUTES` → `IDLE_MINUTES`, and update
the docstrings. Rewrite the affected tests first (they fail), then change the code. Run format, pylint,
mypy, pytest (fast unit set), vulture, `check_file_size`; commit once.

If `watch.py` ends up over the project's file-size limit (`check_file_size`), move the new `stuck`
helper's body into `watch_stuck.py`; if it still does not fit, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/jenkins_tools/watch.py`
- `src/mcp_coder/jenkins_tools/watch_issues.py` — `Entry.wait_reason`, `last_active` comment
- `src/mcp_coder/jenkins_tools/watch_labels.py` — module and `timeout_result` docstrings
- `tests/jenkins_tools/test_watch_github.py`, `tests/jenkins_tools/test_watch_list.py`
  (`test_watch_labels.py::test_timeout_result` and the `"stuck"` exit-code parameter in
  `test_watch_cli.py` stay as they are: still valid)

## WHAT

```python
# watch_issues.Entry
wait_reason: str | None = None  # last printed "waiting: ..." line; None: not waiting
last_active: float = 0.0  # idle timer: follow-up labels and entries without a Jenkins listing

# watch.py
IDLE_MINUTES = 10  # was COORDINATOR_IDLE_MINUTES

def stuck(entry: Entry, repo: Repo, builds: list[BuildInfo]) -> str | None:  # local in watch()
    """Apply the shared stuck rule to a listed bot label; print a changed wait reason.

    Returns:
        The stuck result when M1 / M3 fires, else None
    """
```

## HOW

1. `check_labels`: inside `if label_changed:` add
   `entry.status_first_seen_at = utcnow()` and `entry.wait_reason = None`.
2. `on_finished`, owner branch, after recording the log label:
   ```python
   if owner.status_first_seen_at is not None and owner.log_end is not None:
       owner.status_first_seen_at = max(owner.status_first_seen_at, owner.log_end)
   ```
3. `poll()`, repo loop — after the existing `check_labels(entry)` call:
   ```python
   if entry in fin or (due and entry not in run):
       ended = check_labels(entry)
       if ended is None and repo.ok and entry not in run:
           ended = stuck(entry, repo, current)
       if ended is not None:
           return ended
   ```
4. 10-min loop at the end of `poll()`: after the existing `continue` conditions, skip bot labels of
   listed entries: `if entry.prefix is not None and category in KEEP_WATCHING: continue`
   (`category = labels.workflow.get(shown[0], {}).get("category")`; import `KEEP_WATCHING` from
   `watch_labels`). Use `IDLE_MINUTES`.
5. `--idle` gate in the main loop:
   `watched = any(r.ok and e.shown and not e.missing and not e.wait_reason for r in repos for e in r.entries)`.
6. Docstrings: `watch.py` module docstring (label rule paragraph, quiet limit, RESULT table line
   `RESULT: stuck <label> (<reason>)  a bot label disagrees with its builds (check_label_mismatch:
   M1 / M3); without a Jenkins listing: unchanged for 10 min`, the waiting line among event lines,
   `--idle` and waiting pickups); `watch_labels.py` module docstring ("after the coordinator timeout,
   stuck" → only for entries without a Jenkins listing) and `timeout_result` docstring.

## ALGORITHM (`stuck`)

```
if entry.missing or entry.prefix is None or not entry.shown: return None
if labels.workflow.get(entry.shown[0], {}).get("category") not in KEEP_WATCHING: return None
waiting = functools.partial(repo.waiting, client) if repo.waiting else None
found = stuck_check(entry, labels, [b for b in builds if owner_of(b) is entry], utcnow(), waiting)
reason = found.reason if found and found.kind == "waiting" else None
if reason and reason != entry.wait_reason: say(f"{tag(entry.name)}{reason}")
entry.wait_reason = reason
if found is None or found.kind == "waiting": return None
return finish(("stuck", f"{entry.shown[0]} ({found.reason})"), entry.shown, entry=entry)
```

`finish` → `result` appends `; listed …` after the detail, so the reason lands before it in list mode.

## Tests (rewrite first)

All timing on `FakeClock` (`utcnow=clock.utc`, reads stamped with `read_at` — step 5). Assert the M1
reason by prefix, never a local `HH:MM`. Explicit client and fake setup; no bare `MagicMock` return
values.

`test_watch_github.py` — `run` gets `repo: str | None = "repo"` → `Options(repo=repo)` (builds are
named `repo - #43 - …`):
- busy label unchanged after its build → `RESULT: stuck status-06:implementing (no build running,
  label is stuck; last implement build #1 ended success …` at the first read after the 3-min grace
  (replaces `test_bot_label_unchanged_on_github_is_stuck`; update the expected `clock.now`).
- pickup label waiting (`status-08:ready-pr`, no build, waiting False) → one
  `waiting: executors unknown` line (printed once over several reads), no `stuck`, ends
  `RESULT: idle` after `--idle` (replaces `test_waiting_executor_build_restarts_the_timer`).
- pickup label with a waiting executor build (`waiting=[True, False]`): the first evaluation finds
  the build waiting → no waiting line, no stuck; the next read finds none → one
  `waiting: executors unknown` line, then `RESULT: idle` after `--idle` (never `stuck`). The
  `False` turn is the test's end condition: with `waiting()` True forever the watch never ends.
- M3: dispatch label `status-05:plan-ready` read at start with no build, then an implement build runs
  and ends success without a label change, read after its end → `RESULT: stuck status-05:plan-ready
  (build #1 ended success, label still status-05:plan-ready)`.
- build ends on its start label (log label = shown label) → no immediate stuck.
- `test_lagging_read_does_not_override_a_bot_label`, `test_no_status_label_in_one_read_keeps_watching`:
  still `stuck`, now with the M1 reason; `test_build_starting_when_the_timer_fires_keeps_watching`:
  a build that starts before M1 fires keeps the watch going (adjust the listing timing).
- `status-10:pr-created` in `--issue` mode → still `RESULT: your-turn status-10:pr-created` after
  `IDLE_MINUTES` (existing test, now with `repo`).
- GitHub check failing → no stuck verdict (existing failing-read test, with `repo`).

`test_watch_list.py`:
- `test_stuck_uses_the_entrys_own_timer` → entry B (busy label, no builds) M1 while entry A's build
  runs: `RESULT: stuck owner/repo#12 status-06:implementing (no build running, label is stuck);
  listed …`.
- `test_reads_every_two_minutes`, `test_label_in_a_working_repo_blocks_idle`,
  `test_entry_missing_from_the_cache_is_noted_once` → still `stuck` (M1), update read times / clock.
- `test_waiting_build_restarts_only_the_entrys_timer` → rewrite: `Repo.waiting` called only when the
  first evaluation is M1 (recorded call times), True → no stuck, later False → stuck.
- new (gate, mixed entries): A waiting pickup (`status-08:ready-pr`), B `status-10:pr-created` (not
  waiting, never times out in list mode), no builds, `idle=5` → no `idle` after the 5 min; end
  condition: B's reads turn `status-99:merged` after the idle time has passed → `RESULT: done B …`.
  (No running build in this test: a running build resets the idle timer via `touch_running` and would
  hide the gate.)
- new: both entries waiting pickups, no builds → `RESULT: idle`.
- unchanged (no Jenkins listing, 10-min rule): `test_no_entry_with_a_section_watches_labels_without_listing`,
  `test_unwatched_entry_next_to_a_watched_one_is_only_noted` (`RESULT: stuck … status-06:implementing`
  without reason), `test_pr_created_never_times_out_and_merged_is_done`.

## DATA

`RESULT: stuck <label> (<reason>)[; listed HH:MM:SS]`; wait line `[<entry> ]waiting: …`.
