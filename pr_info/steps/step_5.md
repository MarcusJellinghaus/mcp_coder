# Step 5 — `watch.py`: the changing watch set

## LLM prompt

Read `pr_info/steps/summary.md` (design) and this file. Implement step 5 only: tests first, then the
code. Builds on step 4's event mode and step 3's `rebuild()` / `join_builds()`. List mode and
single / all-builds mode stay unchanged (existing tests unchanged). Run mypy, ruff and pytest
(`extra_args=["-n", "auto"]`), `check_file_size` (750), format, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_tools/watch.py` (hooks + module docstring)
- `tests/jenkins_tools/test_watch_epic_mode.py`

## WHAT

Inside `watch()`:

```python
pattern = options.pattern     # local; list_builds() uses it instead of options.pattern
baseline = False              # the next listing follows a pattern change
def apply_rebuild() -> str | None:
    """Run watch_epic.rebuild; print its note, take a changed pattern, check_labels the joined entries.

    Returns:
        "done" after printing RESULT: done <epic>, else None
    """
```

Hooks (all only when `epic is not None`):
1. **Start, before the first listing** (also with `--watch-only`, also with zero entries): `read_repo(repo, skip=set())`
   for every repo, then `apply_rebuild()`; return its result if any. Compute `unlisted` after this
   (`pattern` is never `None` in epic mode). The later start read in the `not options.watch_only` block is
   skipped in epic mode (`if epic is None and any(...)`); the start check and `check_labels` stay as today.
2. **`--since`**: names map over `epic.open` instead of `entries`; findings →
   `result("unresolved", hit=[e for e in epic.open if e.name in names])` (one event per entry). In epic
   mode this returns `None`, so the `--since` branch does not `return result(...)`: it goes on as without
   findings (`start = last_active = now()`, the entries' timers reset) and the watch continues (step 4
   converted this call site).
3. **Main loop, after each listing**: if `baseline`, add to `previous` the listed builds whose
   `(job_path, number)` it lacks, then `baseline = False`. The start listing already uses the pattern of
   the start `apply_rebuild()`: set `baseline = False` right after it, so the first main-loop listing is
   not baselined and a build that starts and fails in the first interval still joins and raises `problem`.
4. **`poll` start**: `join_builds(epic, entries, repos, changed, now())` before `mine(changed)` is used.
5. **`poll` read gate**: `retry = due and (epic is not None or any(e not in run for e in repo.entries))`.
6. **`poll` end** (after the `IDLE_MINUTES` block): `return apply_rebuild()`.
7. Module docstring: a short "Epic mode (--epic N)" section (candidates, join / leave, `EVENT:` lines,
   `waiting` / `heartbeat`, `RESULT: done <epic>`). If `watch.py` exceeds 750 lines, move that section
   into `watch_epic.py`'s docstring and leave a one-line pointer.

## ALGORITHM (apply_rebuild)

```
found = rebuild(epic, entries, repos, labels, now())
if found.note: say(found.note)
if pattern is None or found.pattern.pattern != pattern.pattern: pattern, baseline = found.pattern, True
for entry in found.joined: check_labels(entry)            # prints label:, sets status_first_seen_at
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
