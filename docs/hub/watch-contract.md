# Watch contract

Specification of `mcp-coder watch`, a read-only front-end of `hub/core`: it builds the headless engine for the watched issues, prints event lines and ends with one `RESULT:` line. The command name is a placeholder until #1876 decides it. #1876 turns every scenario `WC-nn` into one test against the headless engine (#1899) with fake sources; #1877's shadow run checks real differences against the `WX-nn` list. The old watcher is `jenkins_tools/watch*.py` (`tools/jenkins_watch.py`); its tests are mapped in [watch-test-mapping.md](watch-test-mapping.md).

- Epic [#1879](https://github.com/MarcusJellinghaus/mcp_coder/issues/1879); contract [#1875](https://github.com/MarcusJellinghaus/mcp_coder/issues/1875); front-end [#1876](https://github.com/MarcusJellinghaus/mcp_coder/issues/1876); headless engine [#1899](https://github.com/MarcusJellinghaus/mcp_coder/issues/1899); failure excerpt [#1872](https://github.com/MarcusJellinghaus/mcp_coder/issues/1872); stalled builds [#1873](https://github.com/MarcusJellinghaus/mcp_coder/issues/1873).
- `stalled` and the failure excerpt (`log:` block) follow #1873 and #1872; if their decisions change, the scenarios follow.
- Source paths are relative to `src/mcp_coder/`. "Issue decision n" means a decision of #1875, "Findings b" its list of deliberate differences.

## Modes and entry sets

| Mode | Option | Watched rows | Ends on |
|---|---|---|---|
| `issue` | `--issue N [--repo NAME]` | The one issue. Repo: `--repo` (section name or `owner/repo`), else the git remote of the current folder (WX-11) | Its first result |
| `issues` | `--issues N\|owner/repo#N,...` | The listed entries; a bare `N` is in the repo of `--repo`, else of the git remote | The first entry's result; results name their entries |
| `epic` | `--epic N [--issues …]` | The epic's children at a bot or follow-up label (`bots_follow_up`); they join and leave over time (issue decision 7). `--issues` adds children | Only `RESULT: done <epic>` (the epic closed, or every candidate closed or at the merged label) or `RESULT: jenkins-error`; every other result is an `EVENT:` line |
| `all` | no issue option | Configured-repo rows with a running or newly finished executor build (issue decision 6) | `problem`, `stalled`, a log label with `failure: true` (`your-turn`), `unresolved`, `idle`, `heartbeat`, `jenkins-error` |

Coverage: executor jobs (`executor_job_path`) and repos with a `[coordinator.repos.*]` section only (WX-15).

## Options

| Option | Status | Note |
|---|---|---|
| `--issue N` | kept | Mode `issue`; not with `--issues`, `--epic` or `--since` (exit 2) |
| `--issues …` | kept | Mode `issues`; with `--epic`: extra children |
| `--epic N` | kept | Mode `epic` |
| `--repo NAME` | kept | Section name or `owner/repo` (#1876 decision 6); needs `--issue`, `--issues` or `--epic` |
| `--idle MINUTES` | kept | Default 20. No build ran and no label holds the watch → `idle`. Not in epic mode |
| `--stall MINUTES` | kept | Default 60. Passed to the `JenkinsSource` stall threshold (#1873 decision 6) |
| `--report MINUTES` | kept | Default 120. A build still running → `heartbeat` (epic mode: `EVENT: heartbeat <entry>` once per interval) |
| `--output FILE` | kept | Copy of stdout; created exclusively, an existing file → exit 2 |
| `--watch-only` | kept | The first snapshot is a baseline for build results; label results come only from an issue read after start (issue decision 4) |
| `--since MINUTES\|HH:MM[:SS]` | kept | Modes `all`, `issues`, `epic`: a filter on the first snapshot instead of the start check (issue decision 2) |
| `--log-dir DIR` | kept | Default `.scratch`. Saved logs, see below (issue decision 12) |
| `--job PATH` | dropped | Executor jobs of the configured repos only (WX-25) |
| `--limit N` | dropped | The hub lists the newest 50 finished builds per job path (`RECENT_LIMIT`) (WX-25) |
| `--interval SECONDS` | dropped | Sources keep their own intervals (issue decision 13; WX-25) |
| `--list`, `--inspect` | outside the watch | Stay in `jenkins_tools` (`tools/jenkins_watch.py`), untouched (#1876 decision 6) |

Fixed timers:

| Timer | Value | Use |
|---|---|---|
| `IDLE_MINUTES` | 10 | `--issue` at `status-10`: `your-turn` after 10 min unchanged (issue decision 9; `timeout_result`) |
| Jenkins error window | 5 min | `JENKINS` / `EXECUTORS` fact in error on every snapshot for 5 min → `RESULT: jenkins-error` |
| M1 grace | 3 min | `GRACE_MINUTES` of `jenkins_operations/label_mismatch.py` |

Saved logs (`--log-dir`, issue decision 12; WX-24):

- **Failed build** (newly finished after start with `failure`, `unstable` or `aborted`): its log comes from `LogCache` (no new request), is scanned (the `log:` block, #1872's excerpt) and saved.
- **Stalled build:** the saved file is #1873's 20-line tail (`LogCache` stores finished builds only — #1876 decision 8, #1873 decision 9). Not scanned.
- No other build's log is saved or scanned (successful, heartbeat, start-check builds). A build that finished before start has no log (#1872 decision 3; WX-28).

## Line formats

Every line outside a log block starts with `[HH:MM:SS] ` (local time). `<entry>` is the entry as passed (modes `issues`, `epic`); modes `issue` and `all` have no entry name and leave the `<entry> ` prefix out.

| Line | Format | Printed when |
|---|---|---|
| `RESULT:` (issue) | `[HH:MM:SS] RESULT: <name>[ <detail>]` | The watch ends. No `; listed` |
| `RESULT:` (issues) | `[HH:MM:SS] RESULT: <name>[ <entries>][ <detail>][; listed HH:MM:SS]` | The watch ends. `<entries>` comma-separated, as passed; `heartbeat`, `idle` and `jenkins-error` name none. `; listed` when a Jenkins snapshot ran; a stuck reason comes before it |
| `RESULT:` (all) | `[HH:MM:SS] RESULT: <name>[ <detail>]; listed HH:MM:SS` | The watch ends. Always `; listed` (the last successful Jenkins snapshot). `unresolved`, `problem`, `stalled`, `heartbeat`, `jenkins-error` name no build; `your-turn` names one (`; #<n> <display name>`), `idle` the newest (`; newest <build line>`) |
| `RESULT: done <epic>` | `[HH:MM:SS] RESULT: done <epic>[; listed HH:MM:SS]` | Epic mode ends |
| `EVENT:` | `[HH:MM:SS] EVENT: <name> <entry>[ <detail>][; listed HH:MM:SS]` | Epic mode, once per entry state (label and newest build) (`event_line` in `jenkins_tools/watch_epic.py`) |
| Result details | `your-turn <label>`, `your-turn <l1>,<l2>`, `your-turn none`, `your-turn <labels\|none> (<ignore labels>)`, `your-turn <label> (no open PR)`, `your-turn <label> (PR lookup ambiguous)`; `done closed`, `done <merged label>`; `stuck <label> (<reason>)`; `unresolved <n>` (all) / `unresolved <entries>` (issues); `idle; newest <build line>` (all) | — |
| log-scan `label:` | `  label: <from> → <to>` | No timestamp (issue decision 14). For every newly finished build whose `FinishedBuild.log_label` changes the label, successful builds included, independent of the `log:` scan. `<from>`: the row's previous status; `<to>`: `log_label` |
| GitHub-read `label:` | `[HH:MM:SS] [<entry> ]label: <labels\|none>` | A label change seen in an issue read (`check_labels` in `jenkins_tools/watch.py`). A separate line from the log-scan line; unchanged |
| `PR created` | `[HH:MM:SS] [<entry> ]PR created` | Right after a GitHub-read `label:` line whose label has `bots_follow_up` |
| `next:` | `[HH:MM:SS] [<entry> ]next: <commands>` | Before a `your-turn` with one status label, no ignore label, and `vscodeclaude.commands` in `labels.json` (joined with `, `) |
| all-builds label | `[HH:MM:SS] label <label>: #<n> <display name>` | Mode `all`: a finished build's log label without `failure: true` |
| `waiting:` | `[HH:MM:SS] [<entry> ]waiting: <reason>[; Launch bot off: dispatch only by the scheduled job]` | A pickup label with nothing running or queued, once per change of the text. Reason text from the hub (WX-13, WX-17) |
| waiting build | `[HH:MM:SS] [<entry> ]executor build waits for an agent; timer restarted` | A label timer (`IDLE_MINUTES`) ran out while an executor build waits for an agent |
| `note:` | `[HH:MM:SS] note: <text>` | Epic mode: `note: epic #N: no sub-issues found; watching on[; the issue cache has no sub_issues / parent fields (mcp-workspace older than #453?)]`. `--since`: `note: <n> unnamed running build(s), e.g. waiting for an agent; an old failure they retry may be reported`. The old watcher's entry and token notes are gone (WX-11, WX-12, WX-23, WX-33) |
| GitHub check failed | `[HH:MM:SS] GitHub check failed: <error>; watching the builds only` | Once when an `IssueCacheSource` or `PrHealthSource` fact turns to an error (WX-32) |
| GitHub check works again | `[HH:MM:SS] GitHub check works again` | Once when that source recovers (WX-32) |
| build line | `[HH:MM:SS] <status padded to 8> #<n>  <display name>` | A new build or a status change (`describe` in `jenkins_tools/watch_output.py`) |
| start check | `[HH:MM:SS] newest <build line>` | The start check's newest finished build per watched row |
| heartbeat build | `[HH:MM:SS] still <build line>` | Before `heartbeat` / `EVENT: heartbeat`; no log block (WX-24) |
| stalled build | `[HH:MM:SS] no new log output for <N> min: <build line>` | Before `stalled` / `EVENT: stalled`; then the tail line |
| stalled tail | `  log: <path> (last 20 lines, not scanned)` | After the stalled build line: #1873's tail, saved to `--log-dir` (WX-24) |
| Jenkins error | `[HH:MM:SS] Jenkins error: <error>` | At the first and the last failed snapshot of an outage |
| start line | `[HH:MM:SS] watching <entries\|all builds>; <n> builds known` | After the start check (WX-34) |
| look-back | `[HH:MM:SS] unresolved <entry, else <prefix> #<issue>>: <job path> #<n> <status>`; `[HH:MM:SS] no unresolved failures since HH:MM:SS (<n> issues checked)`; `[HH:MM:SS] look-back: listing hit 50 builds, oldest started HH:MM; earlier builds in the window may be missing` | `--since` (WX-18, WX-19). The `unresolved` finding lines come last, right before the `RESULT:` / `EVENT: unresolved` lines |
| `log:` scan block | `  log: <path> (<n> lines; command section: lines <a>-<b>; error <n>, decision <n>, warning <n>)`, or `…; no command section, whole log scanned; …`; then `  label: <from> → <to>` when the log changes the label; then up to 25 matches `  <line number right-aligned in 6>: <text>` (warnings cut at 200 characters); then `  ... <n> more, see the log file` | A failed build (`inspect_log` in `jenkins_tools/watch_labels.py`; #1872's excerpt). No other build (WX-24) |

The formats are unchanged from the old watcher (issue decision 10) except where a `WX-nn` row records a difference. `tools/jenkins_watch_follow.py` prints the lines matching `^(?:\[\d\d:\d\d:\d\d\] |  label: )` and stops after `^\[\d\d:\d\d:\d\d\] RESULT: `; both skills parse the `RESULT:`, `EVENT:`, `label:`, `next:`, `waiting:` and `note:` lines. A format changes only through a `WX-nn` row.

## Exit codes

| Exit | When |
|---|---|
| 0 | Every result except `jenkins-error` |
| 3 | `RESULT: jenkins-error`. Jenkins not configured: before the engine starts, no `RESULT:` line. A `JENKINS` fact error on the first poll is no special case: it runs through the same 5-min window as later errors and ends with `RESULT: jenkins-error` (a shorter outage at start is retried). Today an `Error:` on the first listing exits 3 at once without a `RESULT:` line (WX-29; accepted: the hub has no separate first listing) |
| 2 | Bad arguments; the `--output` file exists; no GitHub token, in every mode (WX-33); an entry in a repo without a `[coordinator.repos.*]` section, or not in the issue cache after the first issue-cache poll (replaces `unwatched`, issue decision 11; WX-12, WX-23). Not on an issue-cache source error: that prints `GitHub check failed` and the watch goes on |
| 1 | A crash (the command's own catch-all; `cli/main.py` would return 2) |

## Deliberate differences

Status: **accepted** — the line or behaviour changes on purpose; **engine change in #1876** — `hub/core` gains a typed cell so the old line stays. Front-ends decide nothing (`docs/hub/architecture.md`). IDs are never renumbered; new rows get the next free number.

| ID | Old watcher | New watch | Why | Status |
|---|---|---|---|---|
| WX-01 | Blocked issue (open native blocker) or ignore label → `your-turn <labels\|none> (<ignore labels>)` | Same line. The hub shows "on hold: …"; the whose-turn cell classifies the row as your-turn and carries the ignore labels | Findings b; label-based like the old `decide` | engine change in #1876 |
| WX-02 | Two or more status labels → `your-turn <l1>,<l2>` | Same line. The hub shows "fix status labels" | Findings b | engine change in #1876 |
| WX-03 | No status label on two reads → `your-turn none` | Same line. The issue is outside `select_active`; the whose-turn cell covers context rows | Findings b; issue decision 5 | engine change in #1876 |
| WX-04 | Unknown status label → `your-turn <label>` | Same line. The hub shows "fix status labels" | Findings b | engine change in #1876 |
| WX-05 | `ignore_status` label (Epic / Overview) → label rule as for any label | Same result. The issue is outside `select_active` unless assigned to me; the whose-turn cell covers context rows | Findings b; issue decision 5 | engine change in #1876 |
| WX-06 | Assigned to someone else → the label rule ignores assignment | Same result. The hub shows "waiting for @x"; the whose-turn cell ignores assignment | Findings b | engine change in #1876 |
| WX-07 | Live session → the label rule ignores sessions | Same result. The hub shows "continue in VS Code" and similar; the whose-turn cell ignores sessions | Findings b | engine change in #1876 |
| WX-08 | `status-10` ready to merge / behind base: keeps watching (`issues`, `epic`); `--issue`: `your-turn` after 10 min unchanged | Same. The hub shows human actions ("ready to merge", "behind base — update branch"); the whose-turn cell classifies `status-10` as keep-watching | Findings b; issue decision 9 | engine change in #1876 |
| WX-09 | M2 never fires (no stuck check while the entry's own build runs) | `stuck <label> (build #<n> <step> still running, label already <label>)` | Findings b; the hub fires M2 by the same rule as in the hub window | accepted |
| WX-10 | Entry without a Jenkins listing: bot label unchanged for 10 min → `stuck <label>`, no reason (`timeout_result`) | Dropped with those entries (exit 2, WX-23). `timeout_result`'s `--issue` `status-10` `your-turn` stays | Findings b; issue decisions 9, 11 | accepted |
| WX-11 | `--issue` without `--repo`: `note: --issue without --repo: no GitHub check, watching the logs only` | Repo from the git remote (`resolve_repo_section`); a repo without a section → exit 2 | Findings b; #1876 decision 6 | accepted |
| WX-12 | Logs-only modes: `note: <entry>: not in the issue cache; watching its build logs only`; `--issue` with a section lacking `repo_url` / `executor_job_path`, or an invalid `repo_url`: `note: … watching the logs only` | Exit 2 at start (not in the issue cache: checked after the first issue-cache poll) | Findings b; issue decision 11 | accepted |
| WX-13 | `waiting: executors unknown` (the watcher passes no executor facts) | `waiting: nothing running or queued`, `waiting: executors busy <busy>/<limit>`, `waiting: queue: <n>`, or `waiting: executors busy <busy>/<limit>; queue: <n>` (`_wait_reason` in `jenkins_operations/label_mismatch.py`; `<limit>` = `coordinator.executor_capacity`, else the online executor total). No line while `EXECUTORS` is unknown (`hub/core/assess/jenkins_mismatch.py` applies no rule then) | Findings b | accepted |
| WX-14 | `EVENT: waiting <entry> <label> (waiting: executors unknown; running builds: epic <E>, executor job <X>)` | `EVENT: waiting <entry> <label> (<hub reason>)`, reason as in WX-13. Both 0 → `waiting: nothing running or queued` (the busy executors are below the limit and the queue is empty: nothing holds the pickup back). Busy → `waiting: executors busy <busy>/<limit>[; queue: <n>]` or `waiting: queue: <n>`. `watch_list_mode.md`'s "both 0 → stop" becomes "`nothing running or queued` → stop" | Findings b; the hub has no per-epic running count | accepted |
| WX-15 | `--job` any job or folder; all-builds mode reports builds that map to no issue (test builds, unnamed builds) | Executor jobs of configured repos only; a build that maps to no issue is not watched | Findings b; #1874 decision 3 | accepted |
| WX-16 | Epic candidates: sub-issues in the epic's repo; other repos only via `--issues` | Sub-issues in every configured repo are candidates; `--issues` still adds entries | Findings b; `LinkIndex.epics` | accepted |
| WX-17 | No launch-bot text | `waiting:` lines of a repo whose launch bot is off end with `; Launch bot off: dispatch only by the scheduled job` (`LAUNCH_BOT_OFF`). Toggles from `hub.json`, read-only; `HubOptions.no_launch` is not set | Findings b; #1899 decision 2 | accepted |
| WX-18 | `--since` lists the newest 100 builds (`LOOK_BACK_LIMIT`): `look-back: listing hit 100 builds, …` | The newest 50 finished builds per job path (`RECENT_LIMIT`): `look-back: listing hit 50 builds, oldest started HH:MM; earlier builds in the window may be missing` | Issue decision 2 | accepted |
| WX-19 | `--since` reads the logs: a build ending on a `failure: true` label → `unresolved <name>: <job path> #<n> label <label>`; `log unreadable: <job path> #<n> <display name>` | No log read: only a bad status (`failure`, `unstable`, `aborted`; end from `JenkinsCell` start and duration) at or after T is `unresolved`; a failure label shows from the GitHub label as `your-turn`. No `label` finding, no `log unreadable` line | Issue decision 2; #1872 decision 3 | accepted |
| WX-20 | Epic membership: children at a bot or follow-up label join and leave | Same rule; needs `bots_follow_up` in `StatusInfo` | Issue decision 7 | engine change in #1876 |
| WX-21 | Remembered PR merged → `done <entry> merged #<pr> into <base>` | `your-turn <entry> status-10:pr-created (no open PR)`; `watch_list_mode.md` maps it to its merged-PR lookup | Issue decision 8; the hub does not detect a merged PR | accepted |
| WX-22 | `your-turn <entry> status-10:pr-created (PR #<n> closed)`; "no open PR" after two reads 60 s apart | `your-turn <entry> status-10:pr-created (no open PR)`, with `PrHealthSource`'s timing | #1876 decision 2 (only a typed "PR checked, none open" reason) | accepted |
| WX-23 | Entry without a section: `note: <entry>: no [coordinator.repos.*] section for <owner/repo>; watching its GitHub labels only`, or `…; not watched` when also not in the issue cache; every entry so → `RESULT: unwatched <entries>` | Exit 2 at start; no `unwatched` result | Issue decision 11 | accepted |
| WX-24 | Saves and scans the log of every finished, stalled, heartbeat and start-check build, success included | Failed (finished) build: log from `LogCache`, scanned (`log:` block) and saved. Stalled build: #1873's 20-line tail saved, not scanned (`  log: <path> (last 20 lines, not scanned)`). Others: nothing saved or scanned, no `log:` block (`still …` stands alone). The `  label:` line does not depend on the scan (issue decision 14) | Issue decision 12; #1876 decision 8; #1873 decision 9 | accepted |
| WX-25 | `--job`, `--limit`, `--interval` | Dropped: exit 2 (unknown argument) | Issue decision 13 | accepted |
| WX-26 | `LAUNCH_PREVIEW` built by `IssueCacheSource` | Off (#1899): no launch status rows, so `select_active` picks nothing from `status_rows` and `_launch_action` changes (its texts "link a branch", "session starts", … do not appear). The whose-turn cell does not depend on it (#1876 decision 2) | #1899 constraint | accepted |
| WX-27 | — (no launch toggles read) | Launch toggles read from `hub.json` once, at construction; changes made later in a running hub window are not seen | #1899 constraint | accepted |
| WX-28 | Start check reads the newest build's log: `log:` block, `  label:` line, saved log; the label comes from that log (`test_first_check_applies_the_label_of_the_newest_build`) | A build that finished before start gets no log read: its `problem` has no `log:` block, no `  label:` line, no saved log; the label comes from the GitHub read | #1872 decision 3 | accepted |
| WX-29 | Jenkins error on the first listing: `Error: <error>` on stderr, exit 3, no `RESULT:` | Runs through the 5-min window: `Jenkins error: <error>` lines, then `RESULT: jenkins-error`, exit 3; a shorter outage is retried | The hub has no separate first listing | accepted |
| WX-30 | `your-turn <entry> status-10:pr-created (PR lookup ambiguous)` from the watcher's own branch lookup | Same line; the whose-turn cell's PR reason also carries "lookup ambiguous", from `PrHealth.branch_status == "ambiguous"` | Summary decision 4; `watch_list_mode.md`'s "stop and ask" keeps working | engine change in #1876 |
| WX-31 | `<entry> PR check failed: <error>` / `<entry> PR check works again` | Dropped; a failed PR read shows as the source-level `GitHub check failed` line | Summary decision 4 | accepted |
| WX-32 | `[<owner/repo> ]GitHub check failed: <error>; watching the logs only, retrying every <N> min` / `[<owner/repo> ]GitHub check works again`, per repo | `GitHub check failed: <error>; watching the builds only` / `GitHub check works again`, once per source error (`IssueCacheSource`, `PrHealthSource`), read from `snapshot.sources`; no repo tag, no retry interval. Label results wait for the next successful read; no `RESULT:`, no exit | Summary decision 4; issue decisions 11, 13 | accepted |
| WX-33 | No GitHub token: `issue` watches the logs only (`note: no GitHub token: no GitHub check, watching the logs only`), `all` needs none; `issues` drops entries without a section and exits 2 only when none is left; `epic` exits 2 | Exit 2 at start in every mode, before the engine starts | Summary decision 4; issue decision 11 | accepted |
| WX-34 | `watching <name pattern> in <job or the whole server>; <n> builds known` / `watching the GitHub labels of <entries>; no Jenkins listing` | `watching <entries\|all builds>; <n> builds known` | No name pattern and no `--job` (WX-15, WX-25) | accepted |

## Scenarios

One row per distinct behaviour (summary decision 2):

- *Mode*: `issue`, `issues`, `epic`, `all`, or `any` for start checks and exit codes common to all modes.
- *Then*: the exact output lines in order, each with a literal `[HH:MM:SS]`, separated by `<br>`, then `exit N`. Lines without a timestamp (`  label:`, the `log:` block) as printed, indent included; a scan block is abbreviated to its first line plus `…`.
- *Diff*: the `WX-nn` the row depends on, or `–`. Where old and new output differ, *Then* holds the new output.

Info lines (GitHub-read `label:`, `next:`, `note:`, `PR created`, `waiting:`, the waiting-build line, `GitHub check failed` / `works again`, the `log:` block, `  label: a → b`) appear in the *Then* cells of the scenarios that print them, not as scenarios of their own; each appears at least once.

### Start and exit (any)

| ID | Mode | Given | When | Then | Diff |
|---|---|---|---|---|---|

### Single issue (issue)

| ID | Mode | Given | When | Then | Diff |
|---|---|---|---|---|---|

### All builds and --since (all)

| ID | Mode | Given | When | Then | Diff |
|---|---|---|---|---|---|

### List (issues)

| ID | Mode | Given | When | Then | Diff |
|---|---|---|---|---|---|

### Epic (epic)

| ID | Mode | Given | When | Then | Diff |
|---|---|---|---|---|---|
