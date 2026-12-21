# Step 1 — Contract and docs

Docs-only commit: the contract is updated before any code (issue constraint). No tests.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Update
> `docs/hub/watch-contract.md`, `docs/cli-reference.md`, `docs/hub/open-decisions.md` (D-31) and
> `docs/hub/watch-test-mapping.md` as described below. Change no code. Keep the contract's style:
> tables, `WX-nn` / `WC-nn` IDs never renumbered, new rows take the next free number (WX-43+,
> WC-100+). Commit as one commit.

## WHERE

- `docs/hub/watch-contract.md`
- `docs/cli-reference.md` (section of `mcp-coder watch`, around the `--epic` row)
- `docs/hub/open-decisions.md` (row D-31)
- `docs/hub/watch-test-mapping.md` (epic rows; update only, the file exists)

## WHAT — `watch-contract.md`

1. **Modes and entry sets**, row `epic`: `--epic N [--repo NAME]`; watched rows are the run set's
   members at a bot or follow-up label; ends only on `RESULT: done <epic>` (the epic closed, or
   every unheld member finished). No `jenkins-error` in epic mode.
2. **Options**: `--issues`, `--watch-only`, `--since` with `--epic` → exit 2; `--log-dir` with
   `--epic` → exit 2 when its value is not the default (`.scratch`). `--log-dir`: epic mode uses the
   run folder.
3. **Fixed timers**: Jenkins error window — epic mode prints `jenkins-down` instead of ending;
   new row `LISTING_FRESH` 2 min (`stuck` / `waiting` only on a fresh build listing, epic mode;
   after a stale spell the wait restarts at the first fresh listing).
4. **New section "Run folder"** (after "Options"):
   - Path: `.scratch/epic_run_<N>/`; epic in another repo than the checkout's git remote:
     `.scratch/epic_run_<owner>_<repo>_<N>/`. Derived from `--epic N` and the repo, created by the
     CLI before `--output` is opened. Holds `run.toml`, `status.md`, `watch_<n>.out` and its
     cursor, saved failure logs. The watcher never deletes anything; `/epic_run` deletes the folder.
   - One writer per file (the issue's table: `run.toml` ← `/epic_run`; `status.md`,
     `watch_<n>.out`, failure logs ← watcher; cursors ← follower; journal ← `/epic_run`, read by nobody).
   - `run.toml` fields table — meaning, type, default, writer (`/epic_run`):
     `held` (list of entry strings, `[]`), `merge` (bool, absent → config `epic_run.merge`),
     `merge_self` (list, `[]`), `handoffs_done` (list of `{ issue = "<entry>", kind = "<status-04 | status-07 | failure label>" }`, `[]`),
     `added` (list, `[]`), `declined` (list, `[]`). Entry strings as in events: `"43"` (epic's repo)
     or `"owner/repo#12"`. Example file.
   - Parse-error rule: TOML error, wrong type, unknown key or bad entry → the watcher keeps the
     last good values and prints `note: run.toml: <error>; keeping the last good values` once per
     file change. Re-read when the mtime changes. The writer uses `save_file` (atomic: temp file +
     `os.replace`) for the whole file, never `edit_file` / `append_file` (not atomic).
   - `status.md`: derived, never read by the watcher; rewritten on change via temp file +
     `os.replace`. Needs GitHub data only: written (and decision events sent) from the first
     GitHub read on, also before the start gate opens, so a Jenkins outage at start does not
     hide it. Columns: `#` (work order), `entry`, `status`, `blockers`, `PR`
     (`#N <readiness>`), `rank` (`blocks N`, `critical`, `cycle`), `next` (the pending decision:
     `analyse`, `final-round`, `close-blocker`, `merge`, or empty), `notes` (`added`, `held`,
     `merge-self`, `outside`, `outside (pending)` — configured repo, not cached yet, not offered
     until it is —, `outside (unwatched repo)`, `declined`, and the not-offered reasons).
     Row order: members in work order, then outside blockers, then reported children of
     unwatched repos. A header line `merge: on | off | config`.
5. **Line formats** — new rows:
   - `jenkins-down`: `[HH:MM:SS] jenkins-down: <error>` — epic mode, once when Jenkins failed for the
     window; `jenkins-back`: `[HH:MM:SS] jenkins-back` — once when it works again after `jenkins-down`.
     Plain lines, no `EVENT:`.
   - Decision events (all `[HH:MM:SS] EVENT: <name> <entry>[ <detail>][; listed HH:MM:SS]`):
     `analyse <entry>`, `final-round <entry>`, `close-blocker <entry>`,
     `merge <entry> PR #<n> <readiness>` (readiness `ready` or `not ready (<parts>)` or `unknown`),
     `outside-blocker <entry> (blocks <entry>)`, `nothing-left <entries>[ (outside: <entries>)]`.
     When each fires: the issue's table (Step 4). Once per state change within one watcher run;
     each start re-sends the current state; held members get none. Sent from the first GitHub
     read on, also before the start gate opens (Jenkins down at start); `; listed` only once a
     build listing exists. `outside-blocker` only once the blocker is cached (configured repo).
   - `note:` additions: `note: <entry>: <reason>; watched, not offered` (reason `an epic`,
     `sub-issue of <entry>`, `repo without a [coordinator.repos.*] section`); the `run.toml` note.
   - `RESULT: done <epic>`: "every unheld member finished, or the epic closed".
   - Quiet line: also before the start gate opens.
6. **Exit codes**: 3 / `jenkins-error` not in epic mode.
7. **Deliberate differences** — new rows (status `accepted`):
   - WX-43 epic mode survives outages (`jenkins-down` / `jenkins-back`, no exit; quiet line before start);
   - WX-44 run folder instead of `--log-dir`; `--issues`, `--watch-only`, `--since` and a
     non-default `--log-dir` rejected with `--epic`;
   - WX-45 run set (sub-issues, `## Children in other repos`, `added`) replaces `--issues` extras;
     outside blockers watched in scope; amend WX-16's "`--issues` still adds entries";
   - WX-46 decision events and `status.md`;
   - WX-47 `stuck` / `waiting` only on a fresh build listing (`LISTING_FRESH`); time without one
     (outage, sleep) does not count towards a wait.
8. **Scenarios "Epic (epic)"**:
   - Setting paragraph: drop `--issues`, `--since`, `--watch-only`; mention the run folder = log dir
     and that `nothing-left` / `merge` lines appear where the state calls for them.
   - Rewrite WC-83 (outage: `Jenkins error: down`, `jenkins-down: down`, `jenkins-back`, no `RESULT:`).
   - Remove WC-78 and WC-80 (`--since` / `--watch-only` in epic mode); rewrite WC-86's second case
     and WC-99 with `added` in `run.toml` instead of `--issues`.
   - Update WC-71, WC-79, WC-84, WC-87 etc. where `nothing-left` or `merge` now print
     (steps 7 and 8 fix the exact lines; adjust the rows there if they differ).
   - New rows WC-100+: Jenkins down at start (quiet line / `jenkins-down`, no exit; `status.md`
     and decision events still appear); no false
     `stuck` on a stale listing (sleep); run folder found/created from `--epic N` alone;
     `status.md` after a poll; half-written `run.toml` keeps the last good values; other-repo
     child via `## Children in other repos` without `--issues`; `## Related` refs are no members;
     new outside blocker → one `outside-blocker` without restart, only once it is cached (no
     event while a configured-repo blocker is uncached); `added` blocker gets decision
     events and stays a member after its link is gone; one row per decision event;
     held member gets no decision event, release re-fires; `RESULT: done <epic>` with a held member.

## WHAT — other docs

- `docs/cli-reference.md`: epic row "the epic done; other results are `EVENT:` lines; never ends on a
  Jenkins outage"; `--epic` names the run folder `.scratch/epic_run_<N>/` (other repo:
  `.scratch/epic_run_<owner>_<repo>_<N>/`); `--issues`, `--watch-only`, `--since` not with `--epic`,
  `--log-dir` not with `--epic` unless it is the default.
- `docs/hub/open-decisions.md` D-31: rationale "the watch ends when its builds end" → add "except
  epic mode, which runs until the epic run is done and survives outages; it writes only its run
  folder (`status.md`, saved logs), never `hub.json` / `hub.log`".
- `docs/hub/watch-test-mapping.md`: epic rows that reference removed / rewritten WC rows.

## DATA

None (docs only).
