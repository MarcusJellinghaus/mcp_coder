# Step 7: docs — module docstring, wrapper usage lines, internal.md

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_7.md`) only. Documentation only; no code changes. Run
`run_format_code`, pylint and pytest (`-n auto`, unit markers excluded) to
confirm nothing broke. One commit.

## WHERE

- `tools/jenkins_watch.py` — module docstring.
- `tools/jenkins_watch.sh`, `tools/jenkins_watch.bat` — the usage comment line.
- `docs/repository-setup/internal.md` — the `tools/jenkins_watch.py` row.

## WHAT / HOW

Module docstring:
- Intro: polls one issue (`--issue`), a list of issues (`--issues`) or all builds.
- Label rule paragraph: GitHub read with `--issue --repo` every 5 min, with
  `--issues` for every entry every 2 min (one cache read per repo); per entry,
  not while that entry's own build runs.
- New `--issues` paragraph: entries `N` (this repo: `--repo`'s section, else
  the git remote) or `owner/repo#N`; duplicates count once; an entry without a
  `[coordinator.repos.*]` section is watched through its GitHub labels only;
  an issue not in the issue cache through its build logs only; list only
  issues in bot steps or `status-10` (a human step returns `your-turn` at
  once); `status-10` never times out; the watch ends at the first entry's
  result — restart with `--since <listed>`.
- `RESULT:` table: list mode names the entries as passed, comma-separated:
  `RESULT: <name> <entries>[ <detail>]; listed HH:MM:SS` for your-turn, done,
  stuck, problem, stalled, unresolved; heartbeat, idle, jenkins-error name none;
  no `; listed` when no Jenkins listing ran. Event lines (`label:`, `next:`,
  `PR created`, waiting build) are prefixed with the entry; GitHub-check lines
  with `owner/repo`.
- `--since`: all builds or `--issues` (not `--issue`).
- Usage: add
  `python tools/jenkins_watch.py --issues N|OWNER/REPO#N[,...] [--repo NAME] [--job PATH] ... [--since MINUTES|HH:MM[:SS]]`,
  and state that `--repo` is a coordinator section name, not `owner/repo`.

`.sh` / `.bat` usage line: add `--issues N|OWNER/REPO#N[,...] [--repo NAME]`
next to `--issue N [--repo NAME]`.

`internal.md` row: "Watch one issue's, a list of issues' (`--issues`, also
other repos as `owner/repo#N`) or all Executor builds …", mention helper module
`tools/jenkins_watch_issues.py`, and `--since` for all builds or `--issues`.

## DATA

None.
