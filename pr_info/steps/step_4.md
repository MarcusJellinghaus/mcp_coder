# Step 4 — `/epic_run` skill and its list-mode rules call `mcp-coder watch`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Update `.claude/skills/epic_run/SKILL.md` and
`.claude/skills/epic_run/watch_list_mode.md` to the new watcher `mcp-coder watch` and its contract
(`docs/hub/watch-contract.md`: "Line formats", "Exit codes", WX list and the `issues` / `epic`
scenarios WC-56, WC-58, WC-63–65, WC-75, WC-76, WC-87 — read them; they are the source). Text only,
no code. One commit.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`

(Both mcp_coder-only: `init` does not deploy `skills/epic_run/`.)

## WHAT — `SKILL.md`

- `allowed-tools`: replace `"Bash(tools/jenkins_watch.sh *)"` and `"Bash(tools/jenkins_watch_follow.sh *)"`
  by `"Bash(mcp-coder watch *)"` and `"Bash(tools/jenkins_watch.sh *)"` (fallback, `--list` / `--inspect`).
- "Watching", epic mode: the watcher is `mcp-coder watch` (`/jenkins_watch` step 1; fallback there).
- Keep "Restart the watcher and re-arm its Monitor only from `main`" and the `TaskStop` of the
  Monitor on every watcher completion / restart.
- "Cross-repo": replace "`/jenkins_watch`'s `--repo` is a coordinator section name, not
  `owner/repo` …" by: `mcp-coder watch --repo` takes a section name or `owner/repo`; `merge-pr`'s
  `--repo` takes `owner/repo`.
- Any other `tools/jenkins_watch*` mention outside the fallback / `--list` / `--inspect`: point it at
  `mcp-coder watch`.
- "Stops that need the user", **Waiting pickup label** (~line 145): replace "an `EVENT: waiting` line
  with no running builds" by the WX-14 rule: an `EVENT: waiting` line whose reason is
  `waiting: nothing running or queued` → stop and report it with that line (busy / queue reasons are
  capacity, one line, as the `waiting` row in `watch_list_mode.md` "Epic mode").
- "Start" (lines 34-35): drop `coordinator.executor_capacity` from the values read and from the
  warning rule ("these three entries" → `epic_run.lanes`, `epic_run.merge`). Its only use was the
  `of C` text of the old `waiting` event; the new watch puts the limit into the `waiting:` reason
  itself (WX-13: `<limit>` = `coordinator.executor_capacity`, else the online executor total).
  `mcp-coder config get --json` stays (lanes, merge).

## WHAT — `watch_list_mode.md`

- Intro: "rules of `mcp-coder watch` (`--epic`, `--issues`)".
- Epic-mode table:
  - `done` row: drop `done <entry> merged #<pr> into <base>`; a merged PR now shows as
    `EVENT: your-turn <entry> status-10:pr-created (no open PR)` (WX-21, WC-87) → the merged-PR
    lookup row in "Results".
  - `stuck <entry>`: unchanged (always with a reason now).
  - `waiting` row: `EVENT: waiting <entry> <label> (<reason>)` with the reason
    `waiting: nothing running or queued` / `waiting: executors busy <b>/<l>[; queue: <n>]` /
    `waiting: queue: <n>` (WX-13, WX-14). "Both 0 → stop" becomes "`nothing running or queued` →
    stop"; busy / queue → one line (capacity, not a fault). Drop the `running builds: epic E,
    executor job X` and `of C` texts.
  - Below the table: drop `unwatched` from "prints no `idle`, `heartbeat` or `unwatched` result" and
    the "An entry's `unwatched` …" bullet.
- "Watch list": `status-10` in list mode: the watch keeps watching it; `PrHealthSource` reads give
  `your-turn <entry> status-10:pr-created (no open PR)` (merged or closed, WX-22) or `(PR lookup
  ambiguous)` (WX-30). Replace "ends the watch when the PR merges, closes, or can't be found".
- "Results" table:
  - `(no open PR)` row: merged before or between runs, **or merged / closed during the watch** →
    merged-PR lookup (merged → after-merge handling incl. the `status-99:merged` write formerly on
    the `done … merged` row; not merged → stop and ask).
  - Drop the `(PR #N closed)` row (WX-22) and the `done <entry> merged #<pr> into <base>` row (move
    its `status-99:merged` / `epic-run-operator` / own-`merge-pr` text to the `(no open PR)` row).
  - `stuck` row: drop "an entry without a section: unchanged for 10 min, no reason".
  - Drop the `unwatched` row (WX-23).
- "Notes": drop the intro sentence about labels-only entries and the rows
  `no [coordinator.repos.*] section …; watching its GitHub labels only`, `no GitHub token: …`,
  `…; not watched`, `not in the issue cache; watching its build logs only`. Add a row
  `GitHub check failed: <error>; watching the builds only` → report; label results wait for the next
  good read; `GitHub check works again` → nothing (WX-32, WX-37). Keep "Any other `note:`".
- "Exit codes":
  - `2` row: bad entry, unresolvable bare `N`, `--repo` naming no valid section, **no GitHub token
    (every mode)**, **an entry in a repo without a `[coordinator.repos.*]` section**, **an entry not
    in the issue cache**, an empty `--issues`, an old tool env (`invalid choice` /
    `unrecognized arguments`: update the installed mcp-coder) → report, stop.
  - `3` without `RESULT:`: Jenkins not configured only (drop "a Jenkins error on the first listing":
    it now ends `RESULT: jenkins-error`, WX-29).
  - `1`: `mcp-coder watch: crashed: <exc>` on stderr → report, stop.
  - Replace "Entry-setup errors come before the output file is opened …" by: start-check errors
    (token, config, Jenkins, `--output`) come before `watch_<n>.out` exists; the not-in-cache exit 2
    (WC-64, WC-65) comes after it exists and holds `label:` lines but no `RESULT:` — in both cases
    read the background task output (stderr), as `/jenkins_watch` step 2; `TaskStop` the Monitor
    (its follower would wait for a `RESULT:` that never comes).
- "`--since`": keep the "no `; listed` suffix → restart without `--since`" rule, worded for the new
  watch: mode `issues` prints `; listed` only when a Jenkins snapshot ran.

## Acceptance

No `unwatched`, `merged #<pr> into`, `PR #N closed`, `not watched`, `watching its GitHub labels only`,
`running builds: epic`, `no running builds`, `executor_capacity` or `jenkins_watch_follow` left in
either file.
