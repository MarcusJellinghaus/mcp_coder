# Step 5 — `watch.py`: the changing watch set

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 5 only: tests first, then the
code. Builds on step 4's event mode and step 3's `rebuild()` / `join_builds()`. List mode and
single / all-builds mode stay unchanged (existing tests unchanged). Run mypy, ruff and pytest
(`extra_args=["-n", "auto"]`), `check_file_size` (750), format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch.py` (hooks + a two-line docstring pointer; expected ~740 lines
  after this step, limit 750)
- `src/mcp_coder/jenkins_tools/watch_epic.py` (module docstring: the "Epic mode (--epic N)" section)
- `tests/jenkins_tools/test_watch_epic_mode.py`

## WHAT

Inside `watch()`:

```python
pattern = options.pattern     # local; list_builds() uses it instead of options.pattern
baseline = False              # the next listing follows a pattern change
def apply_rebuild(start: bool = False) -> str | None:
    """Run watch_epic.rebuild; print its note, take a changed pattern, check_labels the joined entries.

    At start with --watch-only the joined entries only get their label (no decision).

    Returns:
        "done" after printing RESULT: done <epic>, else None
    """
```

`check_labels(entry, decide: bool = True)`: with `decide=False` it returns `None` right after the label
update (`shown`, `status_first_seen_at`, `wait_reason`, the `label:` / `PR created` lines), before
`decide` / `pr_decision` / `finish`. Every existing caller keeps the default.

Hooks (all only when `epic is not None`):
1. **Start, before the first listing** (also with `--watch-only`, also with zero entries): `read_repo(repo, skip=set())`
   for every repo, then `apply_rebuild(start=True)`; return its result if any. Under `--watch-only` the
   joined entries get `check_labels(entry, decide=False)`: no start `your-turn` (Scope 2: `--watch-only`
   skips the start check, never the read); their label is decided at the first due read, as in list
   mode. Compute `unlisted` after this
   (`pattern` is never `None` in epic mode). The later start read in the `not options.watch_only` block is
   skipped in epic mode (`if epic is None and any(...)`); the start check and `check_labels` stay as today.
2. **`--since`**: names map over `epic.open` instead of `entries`; findings →
   `result("unresolved", hit=[e for e in epic.open if e.name in names])` (one event per entry). In epic
   mode this returns `None`, so the `--since` branch does not `return result(...)`: it goes on as without
   findings (`start = last_active = now()`, the entries' timers reset) and the watch continues (step 4
   converted this call site).
3. **Main loop, after each listing**: if `baseline`, `previous = previous + unseen(previous, current)`
   (step 3's helper), then `baseline = False`. The start listing already uses the pattern of
   the start `apply_rebuild()`: set `baseline = False` right after it, so the first main-loop listing is
   not baselined and a build that starts and fails in the first interval still joins and raises `problem`.
4. **`poll` start**: `join_builds(epic, entries, repos, changed, now())` before `mine(changed)` is used.
5. **`poll` read gate**: `retry = due and (epic is not None or any(e not in run for e in repo.entries))`.
6. **`poll` end** (after the `IDLE_MINUTES` block): `return apply_rebuild()`.
7. Docstrings: the "Epic mode (--epic N)" section (candidates, join / leave, `EVENT:` lines,
   `waiting` / `heartbeat`, `RESULT: done <epic>`) goes into `watch_epic.py`'s module docstring;
   `watch.py`'s module docstring gets a two-line pointer ("--epic N: epic mode, see
   mcp_coder.jenkins_tools.watch_epic"), and its "restart it with the remaining entries" sentence is
   marked as list mode. If `check_file_size` still reports `watch.py` over 750, move the `--issues`
   paragraph of its module docstring into `watch_issues.py`'s docstring with a one-line pointer.

## ALGORITHM (apply_rebuild)

```
found = rebuild(epic, entries, repos, labels, now())
if found.note: say(found.note)
if pattern is None or found.pattern.pattern != pattern.pattern: pattern, baseline = found.pattern, True
decide = not (start and options.watch_only)
for entry in found.joined: check_labels(entry, decide)    # prints label:, sets status_first_seen_at
if found.end: return result("done", f" {epic.number}")    # no hit → RESULT: done <epic>; listed …
return None
```

## DATA

- `RESULT: done <epic>[; listed HH:MM:SS]` → `watch()` returns `"done"` (exit 0).
- Reads in epic mode: at start, then whenever `repo.next_read` is due, running builds or not; entries
  with a running build keep their last read (`skip=run - fin`, as today).

## Tests (first) — `tests/jenkins_tools/test_watch_epic_mode.py`

First remove step 4's pre-fill (`repo.read()` + `rebuild()`) from `run_epic`; step 4's tests must still pass.
- read before the first listing: record call order of the fake read and `get_recent_builds`; also with
  `--watch-only` and with zero candidates;
- join via a read (bot label appears on a later read) without a restart; the new entry's `label:` line;
- join via the listing: a new failing build of a candidate that is no entry → `EVENT: problem <entry>`;
- leave after `your-turn`: later reads at that label print nothing; rejoin when a bot label returns;
- rejoined entry back at the same human label with no new build: its `your-turn` is suppressed (same
  state) but it still leaves — after the next rebuild it is not in `entries` nor its repo's `entries`;
- `--watch-only` start: a joined entry (bot label) with an ignore label, and one with an open native
  blocker (`blocked_by_open`) → `label:` line, no `EVENT: your-turn` before the first due read; without
  `--watch-only` the same start prints `EVENT: your-turn`;
- leave silently when the issue is no longer a candidate;
- events for current entries come before the rebuild: a read that both moves entry A to a human label
  and adds B prints A's `your-turn` before B's `label:` line;
- reads when due while all entries' builds run;
- pattern change: an old failing build that enters the listing with the new pattern raises no `problem`;
- no baseline after the start listing: a failing build of a candidate that first shows in the first
  main-loop listing → the candidate joins and `EVENT: problem <entry>`;
- zero candidates → `get_recent_builds` gets a non-`None` `name_pattern` that matches no build;
- `RESULT: done <epic>` when the epic closes, and when every candidate is closed / at `status-99:merged`;
- no candidates → one note, the watch goes on;
- `--since`: `unresolved` events per entry, named by their candidate names; no `RESULT:`, the watch goes on.
