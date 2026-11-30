# #1520 — jenkins_watch: find unresolved failures from the last N minutes

## Goal

All-builds mode (no `--issue`) gets a new option `--since MINUTES|HH:MM[:SS]`. Once at
start, it looks back over the last N minutes (or since the clock time) and reports every
issue whose newest build in that window is still bad (failure / unstable / aborted) or
ended on a `failure: true` label. Found → `RESULT: unresolved <n>; listed HH:MM:SS`, exit 0.
Nothing found → one summary line, then the normal watch loop continues.

Every all-builds `RESULT:` line now ends with `; listed HH:MM:SS`: the local time of the
latest successful build listing. The skill restarts every all-builds watch with
`--since <listed>`, so nothing that finished between two runs is missed.

## Preconditions

#1513 (start check, log labels, `tools/jenkins_watch_labels.py`) and #1519 (output
follower, `--output`) are merged and this branch is rebased onto them. Step 1 checks this.
The plan names #1513's functions (`build_end`, `command_section`, `scan_log`,
`label_change`, `new_label`, `Labels`, `load_labels`, `say`, `result`, `finish`) as they are
on #1513's branch; adapt to the merged code where it differs.

## Architecture / design changes

```
tools/jenkins_watch.py ──imports──▶ tools/jenkins_watch_since.py ──imports──▶ tools/jenkins_watch_labels.py
        │                                  (new, pure)                          (#1513, unchanged)
        └──────────────────────imports──────────────────────────────────────────────▶
```

- **New module `tools/jenkins_watch_since.py`**: one public function, pure:
  `look_back(builds, since, utc_now, download, labels, problem_statuses) -> (lines, found)`.
  It works on a list of builds the caller already fetched, uses an injected download
  callable and an injected UTC time, and prints nothing; the watcher prints the returned
  lines through `say()`. It imports only the #1513 helper module and `mcp_coder`, never
  `tools/jenkins_watch.py` (that import would be circular).
- **Grouping**: builds → (repo, issue) via its own anchored regex
  `^(?P<repo>.+?) - #(?P<issue>\d+) - .+ - #\d+$`. Names that don't match are ignored.
  Per group: drop `not_built` / `unknown` builds, keep the builds in the window, and take the
  newest by start timestamp. Running → skip. Bad status → finding. Success → walk the
  group newest → oldest, downloading logs until the first label line; a `failure: true`
  label → finding. Download error → a "log unreadable" line, and the search of that group
  stops.
- **Window**: a single predicate. A build is in the window when `build_end(b)` is None
  (running / unknown) or is at or after the window start. That covers "started or ended
  in the window" because end ≥ start. A clock time = its latest past occurrence in local
  time, taken from the injected UTC clock with `.astimezone()`; aware datetimes compare
  directly, with no conversion back to UTC.
- **Watcher (`tools/jenkins_watch.py`)**, small hooks only:
  - `--since` (`since_arg`: `time.fromisoformat` when the value contains `:`, else
    `positive_float`); with `--issue`, `--list` or `--inspect` → argparse error.
  - `Options.since`; `watch(..., utcnow=...)` — the injected wall clock.
  - `list_builds(limit)` reads `utcnow()` before each listing call and stores it as
    `listed` only when the call succeeds (a build finishing during the call ends after
    `listed`, so a restart still finds it);
    `result()` appends `; listed HH:MM:SS` whenever `options.issue is None`. One place
    covers every all-builds result, including `jenkins-error` (it keeps the last
    successful listing's time) and `unresolved`.
  - Start: with `since`, the first listing uses limit 100 (look-back), and `look_back()`
    replaces #1513's newest-build check. That listing becomes `previous`, so builds that
    were still running are reported by the normal loop once they finish. Then
    `start = last_active = now()` resets the `--idle` / `--report` timers. `--watch-only`
    plus `--since` therefore behaves like `--since`.
- **No new data types**: `look_back` returns `tuple[list[str], int]` (the lines to print,
  then the number of findings). The finding lines come last.

## Files

Created:
- `tools/jenkins_watch_since.py`
- `tests/tools/test_jenkins_watch_since.py`

Modified:
- `tools/jenkins_watch.py`: `--since`, `Options.since`, `watch()` hooks, module
  docstring; `build_name`, `configured_executor_job`, `make_client` and `positive_float`
  move to `tools/jenkins_watch_since.py` in a separate move-only step (step 2) to keep the
  watcher at or below 600 lines (`positive_float` stays in `tools/jenkins_watch_output.py`
  if #1519 already moved it there)
- `tests/tools/test_jenkins_watch.py`: `--since` argparse tests, `unresolved` in
  `test_every_watch_result_exits_0`, all-builds `RESULT:` assertions accept `; listed …`
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat`: usage comments
- `.claude/skills/jenkins_watch/SKILL.md`: `--since`, the `unresolved` row, the restart rule
- `docs/repository-setup/internal.md`: `RESULT:` values
- `docs/processes-prompts/claude_cheat_sheet.md`: the jenkins_watch row

## Steps

1. `tools/jenkins_watch_since.py` + its unit tests (pure look-back).
2. Move `build_name`, `configured_executor_job`, `make_client`, `positive_float` into
   `tools/jenkins_watch_since.py` (move only, tests unchanged).
3. Wire `--since` and the `listed` suffix into the watcher + tests.
4. Skill, docstring, wrappers and docs.

## Out of scope

- claude-mode-gate's copy of the watcher (downstream port, separate work).
- `mcp-coder gh-tool issue-stats`.
