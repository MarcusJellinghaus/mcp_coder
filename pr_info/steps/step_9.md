# Step 9 — `/epic_run` skill

Skill-text commit; no Python tests.

## LLM prompt

> Read `pr_info/steps/summary.md` (design point 10) and this file (`pr_info/steps/step_9.md`); the
> events, `run.toml` fields and run folder are in `docs/hub/watch-contract.md` — link to it, don't
> copy the format. Rewrite the epic-mode parts of `.claude/skills/epic_run/SKILL.md` and move the
> list-mode rules into `.claude/skills/epic_run/watch_list_mode.md`. List mode's behaviour must not
> change. `SKILL.md` must end up shorter. One commit.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`

## WHAT — `SKILL.md` (epic mode)

- **Start:** `mcp-coder watch --epic N [--repo …] --output <run folder>/watch_<n>.out` (no
  `--log-dir`, `--watch-only`, `--since`, `--issues`); `n` picked as now; Monitor on
  `mcp-coder watch --follow` as `/jenkins_watch`. Run folder `.scratch/epic_run_<N>/` (other repo:
  `.scratch/epic_run_<owner>_<repo>_<N>/`).
- **Old installed tool:** check for `status.md` in the run folder only once the follower reports
  the watcher's `watching` line or a decision event (the watcher writes `status.md` in the step
  that prints them), or 3 min after launch, whichever comes first. Never check right after the
  launch: the first GitHub read is still running then. No `status.md` at that point → tell the
  user to update the installed mcp-coder; stop. `status.md` needs only the first GitHub read, not
  Jenkins, so a Jenkins outage at start doesn't trigger this. No fallback to
  `tools/jenkins_watch.sh` in epic mode.
- **Resume:** an existing `run.toml` → one line (`resuming: held #12, merge on, 1 hand-off used`),
  offer to start fresh (fresh = `run.toml` replaced by an empty one through `save_file`).
- **Status table:** from `status.md` (no per-issue GitHub reads for the table).
- **Events → actions** (one each): `analyse` → analysis lane; `final-round` → final round
  (merged-PR lookup first, as today); `close-blocker` → the stop asking the user to close it;
  `merge` → "Merging"; `outside-blocker` → ask once "add <entry> to the run? (blocks <entry>)
  yes / no" (doesn't block; yes → `added`, no → `declined`; unanswered at a resume → asked again);
  `nothing-left` → combine with lanes / branch steps, then the "Nothing left to run" stop;
  existing `your-turn`, `stuck`, `problem`, `stalled`, `waiting`, `heartbeat`, `done` as today;
  `RESULT: done <epic>` → "End"; `jenkins-down` → one line; `jenkins-back` → nothing.
- **Lane rule (only work-picker text kept):** when a lane frees, take the next entry whose `next`
  is `analyse` in `status.md` order; skip an entry with an open question to the user in this
  session.
- **`run.toml` writes** (through `save_file`, whole file, never `edit_file`; journal each change):
  hold / release → `held`; `merge-self` → `merge_self`; merge on/off → `merge`; each clear-cut
  hand-off fixed → `handoffs_done` (`{ issue, kind }`; one per member per kind); outside-blocker
  answers → `added` / `declined`. Link the contract's "Run folder" section for the format.
- **Issues the run creates:** one that blocks a member gets its question through
  `outside-blocker` only; any other keeps today's question (yes → sub-issue link, or listed under
  `## Children in other repos` for another repo).
- **Cleanup:** at "End" or when the user stops the run: `TaskStop` the watcher and its Monitor, then
  `delete_directory(<run folder>, recursive=True)`; the journal stays; the `merge_pr_*` log rule stays.
- **Remove:** hand-built `--issues` lists and related-issue lists, restart rules, the work picker
  (except the lane rule), "nothing left" detection, journal re-parsing on resume ("latest line
  wins"), the dated run-folder name, `--log-dir`, the per-issue status-table reads.
- **Keep:** analysis, approvals, step skills, merging through the operator, stops, failure
  diagnosis, Trusted authors, Logs (journal as history, not read back; Bash log).

## WHAT — `watch_list_mode.md`

- Intro: `/jenkins_watch`'s watcher mechanics apply unchanged — **except epic mode** (own run
  folder, no `--log-dir` / `--watch-only` / `--since`, no restarts).
- Epic-mode section: replace with the event table (decision events + existing events), the
  `jenkins-down` / `jenkins-back` / `note:` lines, "only `RESULT: done <epic>` ends it", and a
  pointer to the contract.
- Receives the list-mode rules moved from `SKILL.md`: the journal-held list (`list` / `add` /
  `drop` lines, read on resume, latest line wins), held set / `merge` / `merge-self` / hand-offs as
  journal lines in list mode, the dated run folder `.scratch/jenkins_watch_<run key>_<start date>/`,
  `--watch-only` / `--since` restart rules, related issues added to `--issues`, rebuilding the watch
  list on each event.

## DATA

None (skill text).
