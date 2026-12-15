# Summary: contract for `mcp-coder watch` (#1875)

## Goal

Write the contract the new `mcp-coder watch` (#1876) is built and tested against. It contains:

- **scenarios** — situation and exact expected output per mode and result;
- **deliberate differences** — where the new watch reports differently from the old Jenkins watcher (`jenkins_tools/watch*.py`), and why;
- **test mapping** — every old `tests/jenkins_tools/test_watch*.py` test function → a scenario ID, or "dropped" with a reason.

Read issue #1875 first (`github_issue_view(1875)`): its "Findings from #1874" and its Decisions 1–15 are fixed input. Don't reopen them. Paths below are relative to the repo root; source paths in the docs are written relative to `src/mcp_coder/`, as in the issue.

## Architectural / design changes

None in code. This is a documentation-only change:

- `docs/hub/watch-contract.md` becomes the **specification** of the new watch front-end. #1876 turns each `WC-nn` scenario into one test against the headless engine (#1899), and #1877's shadow run checks real differences against the `WX-nn` list.
- `docs/hub/watch-test-mapping.md` is **transitional**: it accounts for every old test until #1878 deletes the old watcher, its tests and this file.
- The contract assigns every difference to either "accepted" (the line changes on purpose) or "engine change in #1876" (`hub/core` gains a typed cell so the old line stays). Front-ends decide nothing (`docs/hub/architecture.md`).

## Files

| File | Change |
|---|---|
| `docs/hub/watch-contract.md` | new — modes and entry sets, options, line formats, exit codes, differences (`WX-nn`), scenarios (`WC-nn`) |
| `docs/hub/watch-test-mapping.md` | new — header (commit, count), reason codes, one table per old test file |
| `docs/hub/README.md` | modified — one row for `watch-contract.md` (the mapping is transitional and gets no row) |

No source, test, or config files change. Not TDD: there is no code to test. The project's normal checks run as usual. CI's file-size check (750 lines) applies to both `.md` files; split a file further if it would exceed it.

## Plan-level decisions (made in planning, binding for the steps)

1. **IDs:** scenarios `WC-nn` (issue decision 15), differences `WX-nn`. Both are numbered consecutively and never renumbered once written. Existing prefixes to avoid: `R-`, `N-`, `D-`, `W-`, `F-`, `G-`, `M1`–`M3`.
2. **Scenario table** (one row per scenario): `ID | Mode | Given | When | Then | Diff`.
   - *Then* holds the exact output lines with a literal `[HH:MM:SS]` placeholder, plus `exit N`.
   - *Diff* is a `WX-nn` or `–`.
   - Mode is one of `issue`, `issues`, `epic`, `all`, or `any` for the start checks and exit codes common to all modes.
3. **Scenarios cover distinct behaviours, not old tests.** Several old tests may map to one scenario. Required:
   - every result type at least once: `your-turn`, `done`, `stuck`, `problem`, `stalled`, `idle`, `heartbeat`, `jenkins-error`, `unresolved`; `unwatched` as its replacement exit 2;
   - every mode at least once;
   - mode-specific rows only where the mode changes the output (entry names in `issues`, `EVENT:` in `epic`, `; listed` in `all`);
   - the scenarios the issue names: `--since` truncation, unnamed waiting executor build, the PR variants, epic `EVENT:` lines, `RESULT: done <epic>`.
4. **Info lines** (`[<entry> ]label: <labels|none>` from the GitHub read, `next:`, `note:`, `PR created`, `waiting:`, the waiting-build line, `GitHub check failed` / `GitHub check works again`, the `log:` scan block, `  label: a → b`) appear in the *Then* column of the scenarios that print them, not as scenarios of their own. Each appears at least once. #1876 decision 2 gives only the typed "PR checked, none open" reason, so two PR outputs have no typed signal yet:
   - `your-turn <entry> status-10:pr-created (PR lookup ambiguous)`: **engine change in #1876** (`WX-nn`) — the whose-turn cell's PR reason also carries "lookup ambiguous", from `PrHealth.branch_status == "ambiguous"`; the line stays, and `watch_list_mode.md`'s "stop and ask" keeps working;
   - the per-entry `<entry> PR check failed: <error>` / `<entry> PR check works again` lines: **accepted** (`WX-nn`) — dropped; a failed PR read shows as the source-level `GitHub check failed` line below. They appear in no *Then* cell.
   - **GitHub read failures** (an `IssueCacheSource` or `PrHealthSource` source error: rate limit, network, server): the watch keeps running on Jenkins facts, prints `[HH:MM:SS] GitHub check failed: <error>; watching the builds only` once when the source fact turns to an error, and `[HH:MM:SS] GitHub check works again` once when it recovers. Label results wait for the next successful read. No `RESULT:`, no exit — as today. Also after a start on an issue-cache error (step 3's negative exit-2 case): the start gate opens, the failed line prints, no exit 2. Status: accepted (`WX-nn`): one line per source error instead of per repo (no `<repo> ` tag), no "retrying every N min" (sources keep their own intervals, issue decision 13), and "builds" instead of "logs" (logs-only modes are gone, issue decision 11). The front-end reads the error from `snapshot.sources` (typed `Fact` error), so no engine change.
   - **No GitHub token:** exit 2 at start in every mode, before the engine starts. Status: accepted (`WX-nn`) — today `--issue` and all-builds mode watch the logs only, and list mode exits 2 only when no entry has a section (issue decision 11).
5. **Difference rule** (issue decision 10: a line changes only where the contract records a difference):
   - If #1876's typed cells (whose-turn class, mismatch kind/reason, failed-newest-build flag, `bots_follow_up`) let the old line stay → mark "engine change in #1876".
   - If the line or behaviour changes → mark "accepted", with the reason.
   - Defaults:
     - **Engine change in #1876:** blocked / ignore label, several status labels, no status label, unknown status label, `ignore_status` labels, assigned to someone else, live session (the whose-turn class is label-based, like the old `decide`, and ignores assignment and sessions); `status-10` ready-to-merge / behind-base (keeps watching); epic membership (`bots_follow_up`, issue decision 7); `(PR lookup ambiguous)` (typed PR reason, decision 4).
     - **Depends on a check (step 2):** unnamed waiting executor build counts as the step queued (no `stuck`) → engine change in #1876 only if `hub/core/assess/jenkins_mismatch.py` counts queue items only (#1874 marks this unverified). That engine change would also change M1 in the hub UI; the `WX-nn` row says so. If the hub already counts the unnamed build, there is no difference and the scenario has `–` in *Diff*.
     - **Accepted:**
       - M2 gives `stuck … (<M2 reason>)`;
       - no-listing 10-min `stuck` dropped;
       - `--issue` without `--repo` takes the repo from the git remote;
       - logs-only modes gone, `unwatched` → exit 2;
       - `waiting:` reason text from the hub;
       - epic `EVENT: waiting` running-build counts replaced by the hub's executor text. The `WX-nn` row names the hub text that replaces `running builds: epic E, executor job X` with both 0 (the "nothing running or queued" case in `hub/core/assess/jenkins_mismatch.py`; take the exact text from the source) and the text for the busy case, so the "both 0 → stop" rule of `.claude/skills/epic_run/watch_list_mode.md` can be rewritten against it;
       - per-entry `PR check failed` / `PR check works again` dropped (decision 4);
       - GitHub read failures: `GitHub check failed: <error>; watching the builds only` / `GitHub check works again`, one line per source error, no repo tag, no retry interval (decision 4);
       - no GitHub token → exit 2 at start in every mode (decision 4);
       - coverage (executor jobs and configured repos only);
       - epic mode includes other-repo sub-issues;
       - launch-bot toggles read from `hub.json`, read-only;
       - merged PR → `your-turn … (no open PR)` (decision 8);
       - `(PR #N closed)` folds into `(no open PR)`, with `PrHealthSource`'s timing instead of two reads 60 s apart;
       - `--since` window 50 builds instead of 100, with no log read (decision 2);
       - the start check reads no log of a build that finished before start (#1872 decision 3): its `problem` has no `log:` block, no `  label:` line and no saved log, and its label comes from the GitHub read — the old start check took the label from the newest build's log (`test_first_check_applies_the_label_of_the_newest_build`);
       - saved logs (decision 12): a failed (finished) build's log comes from `LogCache` and is scanned (`log:` block, #1872's excerpt); a stalled build's saved file is #1873's 20-line tail (`LogCache` stores finished builds only, #1876 decision 8; #1873 decision 9) and is not scanned; other builds' logs are neither saved nor scanned. The `  label: <from> → <to>` line does not depend on the scan: it is printed for every newly finished build whose `FinishedBuild.log_label` changes the label (issue decision 14), successful builds included;
       - `LAUNCH_PREVIEW` off (#1899): no launch status rows, so `select_active` picks nothing from `status_rows` and `_launch_action` changes;
       - launch toggles read from `hub.json` once at construction (#1899): changes made later in a running hub window are not seen;
       - a `JENKINS` fact error on the first poll runs through the 5-min window (`RESULT: jenkins-error`, exit 3) instead of today's immediate `Error:` on the first listing, exit 3, no `RESULT:` line — the hub has no separate first listing;
       - `--job` / `--limit` / `--interval` dropped (decision 13).
6. **Mapping rules:**
   - Count test **functions** (`def test_`), not parametrized items.
   - A *loop test* drives `watch()`, `main()` or `run()` of the old watcher and gets one row: `test name | WC-nn` or `dropped: <code>[ — note]`.
   - Tests of a pure helper get one grouped row per helper module: `<n> helper tests (<module>) | covered by WC-… / surviving test file`. A module whose tests split by reason gets one grouped row per reason, each with its own count (e.g. `test_watch_issues.py`, step 3).
   - **Reason codes**, defined once in the mapping header:
     - `internal`: a timing, caching or download detail of the old loop with no output of its own;
     - `option`: an option that was removed (`--job`, `--limit`, `--interval`);
     - `logs-only`: a no-token, no-section or not-in-cache entry (issue decision 11);
     - `kept`: `--list` / `--inspect`, which stay in `jenkins_tools` (#1876 decision 6; #1878 decides their place);
     - `hub`: the hub's own tests cover it (name the file).
7. **Commit and count:** the mapping header records the commit the tests were read at (`git rev_parse HEAD` when the step starts) and the counted functions. Planning counted 315 at `ca4765f2`. If the count differs, record the actual count.

## Per-file function counts (at planning, `ca4765f2`)

| File | Functions | Step |
|---|---|---|
| `test_watch.py` | 23 | 2 |
| `test_watch_github.py` | 23 | 2 |
| `test_watch_since.py` | 37 (11 loop: `test_watch_since_*`, `test_all_builds_problem_*`, `test_jenkins_error_keeps_*`, `test_listing_dropped_*`, `test_build_finishing_*`; 26 helper) | 2 |
| `test_watch_log_cache.py` | 7 | 2 |
| `test_watch_cli.py` | 25 | 2 |
| `test_watch_output.py` | 1 | 2 |
| `test_watch_labels.py` | 19 (7 `inspect_log`, 12 label helpers) | 2 |
| `test_watch_labels_github.py` | 16 | 2 |
| `test_watch_stuck.py` | 15 | 2 |
| `test_watch_list.py` | 24 | 3 |
| `test_watch_prs.py` | 29 (6 loop: `test_watch_*`; 23 helper) | 3 |
| `test_watch_cli_issues.py` | 7 | 3 |
| `test_watch_issues.py` | 26 | 3 |
| `test_watch_epic.py` | 33 | 3 |
| `test_watch_epic_mode.py` | 10 | 3 |
| `test_watch_epic_mode_candidates.py` | 18 | 3 |
| `test_watch_epic_polls.py` | 2 | 3 |
| **Total** | **315** | |

## Steps

| Step | Content |
|---|---|
| [step_1.md](step_1.md) | Fixed sections of the contract (modes, options, line formats, exit codes, differences), mapping header, README row |
| [step_2.md](step_2.md) | Scenarios and mapping rows: single issue, all builds, `--since`, CLI, label / stuck / log helpers |
| [step_3.md](step_3.md) | Scenarios and mapping rows: list mode and epic mode, then the completeness check |
