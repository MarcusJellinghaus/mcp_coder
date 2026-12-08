# Summary — #1643: `jenkins_watch --epic N` (epic mode)

## Goal

`tools/jenkins_watch.py --epic N` derives the watch list from the epic itself, keeps running when a
sub-issue needs a look, and prints one `EVENT:` line per issue instead of ending. `/epic_run` starts
the watcher once per session instead of ~70 times.

## Architecture / design changes

**Epic mode = list mode + one `Epic` state object.** `watch()` gets a new optional parameter
`epic: Epic | None`. In epic mode it still receives a `WatchList`, but its `entries` and every
`repo.entries` start empty and are changed in place (join / leave). Everything list mode already
does (`entry_of`, missing notes, PR check at `status-10`, no timeout at `status-10`, `stuck_check`)
works unchanged. With `epic is None` nothing changes: `--issues` alone behaves as today.

**Every candidate is an `Entry`.** `Epic.known` maps a key `(lower-cased owner/repo, number)` to one
`Entry` per issue for the whole run (reused on rejoin). The watched set is a subset of it. This lets
the existing helpers work on candidates unchanged:
- Jenkins pattern = `combined_pattern(open candidates) or NEVER` (`NEVER` matches nothing → never `None`,
  never "all builds");
- join from the Jenkins listing = `entry_of(build, epic.open)`;
- `--since` names = today's names expression over `epic.open`.

**Pure helpers in a new module `jenkins_tools/watch_epic.py`** (like `watch_since` / `watch_stuck`:
no printing, no clock, no import of `watch`):
- `candidates(cached, epic_repo, epic, extra)` — table-tested over plain dicts
  (`Sequence[Mapping[str, Any]]`, not `IssueData`, so mypy stays clean with an older mcp-workspace);
- `setup_epic(...)` — reuses `setup_issues(f"{epic},{issues}")`, so the epic resolves exactly like a bare
  `--issues` entry; no parser refactor;
- `rebuild(...)` — leave / join / open candidates / pattern / end / no-candidates note;
- `join_builds(...)` — join on a new build in the listing;
- `fresh(entry, key)` — the single repeat check;
- the event-mode decisions, so `watch.py` keeps only the calls (issue: "File sizes"):
  `report(epic, name, hit, newest)` (repeat check per entry + leave after `your-turn` / `done`, also
  when suppressed), `event_line`, `heartbeat_key`, `waiting_key`, `waiting_detail`, `unseen` (the
  baseline after a pattern change).

What stays in `watch.py` (closures over its state, I/O, printing): `event()`, `suffix()`, `newest()`,
the `result()` epic branch, the `stalled_build` list, the extra executor-job listing of `waiting`,
`apply_rebuild()` and the hooks.

**Join rule:** open, and `current_status(log label, read)` is one bot label (`bot_pickup` / `bot_busy`)
or a `bots_follow_up` label (`status-10`), and differs from `entry.shown`. `current_status` already
handles a read that lags behind the log; the `shown` comparison keeps an entry that just left after
`your-turn` / `done` from rejoining at the same label (e.g. `done merged` while the label is still
`status-10`). An entry dropped as a non-candidate gets `shown = None`, so it can rejoin later.

**Leave rule:** after a `your-turn` / `done` result (`epic.left`, set by `report()` whether or not the
event is printed), or silently when no longer a candidate.
`rebuild()` runs once at start and at the end of every poll (pure, no I/O), so the events for the
current entries always come before the rebuild.

**One repeat mechanism:** `Entry.reported: set[tuple]`. An event prints only if its key is new:
- most events: `(name, shown labels, newest build number)` — "once per entry state";
- `waiting`: `("waiting", label, status_first_seen_at)` — once per wait at a label. `Entry.reported`
  lasts the whole run (entries are reused on rejoin), so the key holds the wait's start: a sub-issue back
  at the same pickup label later waits again with a new event. Recorded only after the extra listing
  succeeded and the event is printed; a `JenkinsError` of that extra listing is caught on its own: no
  event, key unstored, the poll goes on, not a failed poll (`jenkins-error`);
- `heartbeat`: `("heartbeat", build number, elapsed // --report)` — once per `--report` interval.

**Output:** `result()` gains `before: str | None` (the `next:` line, printed just before the
`RESULT:` / `EVENT:` line), so a suppressed event also drops its `next:` line. In epic mode, a result
with entries prints `EVENT: <name> <entry>[ <detail>]; listed HH:MM:SS` per fresh entry and returns
`None` (the loop continues). Callers that did `return result(...)` now return only a non-`None`
result. Only `RESULT: done <epic>` and `RESULT: jenkins-error` end an epic watch.

**Reads:** `read_issues` returns `IssueReads(reads, cached, read_at)`. A repo's read in `_repo` becomes
dynamic: it asks for `repo.always` (epic + `--issues` entries of that repo; empty in list mode) plus the
current entries, and stores the result in `repo.last`. In list mode the asked numbers are identical to
today. Epic mode reads all repos at start (also with `--watch-only`, also with zero entries) before the
first Jenkins listing, then whenever due, regardless of running builds. Under `--watch-only` the start
rebuild gives joined entries their label only (`check_labels(entry, decide=False)`): no start
`your-turn`; the first due read decides.

**Pattern changes:** after any change, the first listing under the new pattern adds the builds it sees
for the first time to `previous`, so old failures raise no `problem`; a running one is still reported
when it finishes.

**Per-issue `waiting` / `heartbeat`** replace the global `idle` / `heartbeat` results in epic mode;
`unwatched` becomes the existing per-entry note only.

## Files

Created:
- `src/mcp_coder/jenkins_tools/watch_epic.py`
- `tests/jenkins_tools/test_watch_epic.py` (the module `watch_epic.py`: `candidates`, `setup_epic`, `rebuild`,
  `join_builds`, `fresh`, `report`, `event_line`, `heartbeat_key`, `waiting_key`, `waiting_detail`, `unseen`)
- `tests/jenkins_tools/test_watch_epic_mode.py` (epic-mode behaviour of `watch()` in `watch.py`; a separate
  file next to `test_watch.py` / `test_watch_list.py`, as list mode has its own; `test_watch_list.py` is ~670 lines)

Modified:
- `src/mcp_coder/jenkins_tools/watch_labels.py` — `IssueReads`, `issue_read()`, `read_issues` return value, `GitHubCheck.read`
- `src/mcp_coder/jenkins_tools/watch_issues.py` — `Repo.always`, `Repo.last`, dynamic read in `_repo`, `Entry.reported`
- `src/mcp_coder/jenkins_tools/watch.py` — `epic` parameter and hooks, module docstring
- `src/mcp_coder/jenkins_tools/watch_cli.py` — `--epic`
- `tools/jenkins_watch.py`, `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat` — usage text
- `tests/jenkins_tools/test_watch_labels_github.py`, `tests/jenkins_tools/test_watch_issues.py`, `tests/jenkins_tools/test_watch_cli.py`
- `.claude/skills/epic_run/SKILL.md`, `.claude/skills/epic_run/watch_list_mode.md`
- `docs/repository-setup/internal.md` (the `tools/jenkins_watch.py` row)

Not changed: `tools/jenkins_watch_follow.py` (event lines are timestamped and pass unchanged),
`.claude/skills/jenkins_watch/SKILL.md`, `hub/` (`jenkins_tools` may not import `hub`).

## Steps

1. `read_issues` returns the raw cache; dynamic repo read (`watch_labels`, `watch_issues`).
2. `watch_epic.py`: `Epic`, `candidates()`, `setup_epic()`.
3. `watch_epic.py`: `rebuild()`, `join_builds()`, `fresh()` and the event-mode helpers (`report`,
   `event_line`, `heartbeat_key`, `waiting_key`, `waiting_detail`, `unseen`); `Entry.reported`.
4. `watch.py`: event mode (events instead of results, per-issue `waiting` / `heartbeat`) through step 3's helpers.
5. `watch.py`: the changing watch set (start read, rebuild, joins, pattern, `done <epic>`, `--since`).
6. `watch_cli.py`: `--epic`, usage texts.
7. Skills and docs.

## Constraints

- File-size limit 750 lines (`check_file_size`). `watch.py` is 647 lines; with the decisions in
  `watch_epic.py` and the epic-mode docstring section there (a two-line pointer in `watch.py`), expected
  ~705 after step 4 and ~740 after step 5. Fallback if still over: move the `--issues` paragraph of
  `watch.py`'s docstring into `watch_issues.py`'s docstring with a one-line pointer.
- Tests stop the loop with a fake sleep that raises after N polls, or by closing the epic in the fake read;
  all timing on `FakeClock` (`tests/jenkins_tools/test_watch.py`).
- Pytest: `extra_args=["-n", "auto"]`; checks: mypy, ruff, pytest, lint-imports, tach; pylint in step 7.
