# Step 3 — `.claude/skills/epic_run/watch_list_mode.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly. Use MCP
> tools only. Source: issue #1518, section "Watcher list mode (content of
> `watch_list_mode.md`)" (`github_issue_view(1518, include_comments=False, max_lines=1000)`).
> Check it against the module docstring of the watcher in `tools/` (read only). Paraphrase it
> short; don't copy it verbatim. Run the checks listed in the summary, then make one commit.

## WHERE

New file `.claude/skills/epic_run/watch_list_mode.md`. It is a supporting file with no
frontmatter. `SKILL.md` follows in step 4, so `test_all_repo_skills_load` is unaffected.
`mcp-coder init` deploys every file in the skill folder.

## WHAT

A heading, then one sentence: these are the list-mode (`--issues`) rules of
`tools/jenkins_watch.sh` in the mcp-coder repository. `/jenkins_watch`'s result table covers
only one issue or all builds, and its watcher mechanics (run folder, n, Monitor) apply
unchanged.

1. **Watch list.** Open sub-issues at a bot step or at `status-10`.
   - Entries are `N` or `owner/repo#N`, comma-separated.
   - The watch ends at the first entry's result. Restart the watcher with the watch list
     rebuilt from the status table (open sub-issues at a bot step or `status-10`), including
     the entry just acted on.
   - `status-10` never times out in list mode.
   - Empty list (only human steps): don't start the watcher. Only a user message or a
     restart of `/epic_run` triggers the re-read.
2. **Results table** (result | meaning | action):
   - Per-entry results name the entries as passed; global ones name none.
   - `your-turn <entries>` → run that step.
   - `done` → after-merge handling.
   - `stuck` → stop (`SKILL.md` "Stops that need the user").
   - `problem` / `stalled` → failure handling.
   - `unresolved` → diagnose each named entry.
   - `unwatched` → stop and ask.
   - `jenkins-error` → report; suggest `mcp-coder verify`.
   - `idle` → re-read the entries' labels. A bot label → restart; otherwise act. A list of
     only `status-10` entries can still end `idle` (GitHub reads failing) → restart.
   - `heartbeat` → one line; restart.
3. **Notes table** (note | action):
   - `<entry>: no [coordinator.repos.*] section for owner/repo; watching its GitHub labels
     only` → expected, no action.
   - `no GitHub token: …` → no entry gets a GitHub read, so `closed` is never seen → report,
     stop.
   - `<entry>: no [coordinator.repos.*] section and not in the issue cache; not watched` →
     stop and ask.
   - `<entry>: not in the issue cache; watching its build logs only` → report. Re-read that
     issue's labels on each event.
   - Any other `note:` → report, continue.
4. **Exit codes table:**
   - `2` with `--output … exists` → pick a new n (as `/jenkins_watch` step 1.5).
   - Other `2` (bad entry, unresolvable `N`, bad `--repo`, no token and no entry with a
     section, `--issues` with no entry) → report, stop.
   - `3` with `RESULT: jenkins-error` → as that result.
   - `3` without `RESULT:` (Jenkins not configured, also when no entry has a section; or a
     Jenkins error on the first listing) → report; suggest `mcp-coder verify`.
   - `1` without `RESULT:` → report the background task output, stop.
   - Entry-setup errors go to stderr only (no `watch_<n>.out`) → read the background task
     output, as `/jenkins_watch` step 2.
5. **`--since` paragraph:**
   - Restart with `--since <listed>` from the ended run's `RESULT:` line. No `; listed`
     suffix → restart without `--since`.
   - `listed` is whole-second, so a build ending in the same second can come back as
     `unresolved`: at worst a duplicate analysis.
   - `--since HH:MM:SS` means the last 24 h. After a pause of more than about 23 h, restart
     without `--since` and with `--watch-only`.
6. **`--watch-only` paragraph:**
   - First start and resume (no `--since`): use `--watch-only`. Without it, the start check
     re-reports a handled failure whose retry build hasn't started, or acts on a stale log
     label. The status table rebuilt from GitHub covers the human-step labels.
   - Restarts after the manager's own status writes use `--since <listed>`. `--watch-only`
     is optional there (it only delays a human label by about 2 min). The two flags combine.

## HOW

- Write the file with `save_file`.
- Put "in the mcp-coder repository" on every line that names a backticked `tools/…` or
  `docs/…` path.
- Name no module file of the watcher: no `.py`, no "python". Mention no internal constants.

## ALGORITHM

None (reference text).

## DATA

Three Markdown tables (results, notes, exit codes) and two short paragraphs.

## Precondition

The issue's "Watcher list mode" section is readable, and `tools/jenkins_watch.sh` exists.
Otherwise write one line to `pr_info/.blocked.txt` and stop.

## Commit

`feat(skills): epic_run watcher list-mode rules`
