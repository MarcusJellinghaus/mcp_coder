# Step 1: fixed sections of the contract, mapping header, README row

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, then issue #1875 (`github_issue_view(1875)`), including "Findings from #1874" and Decisions 1–15. Implement step 1 only: create `docs/hub/watch-contract.md` with the fixed sections below and an empty scenario part; create `docs/hub/watch-test-mapping.md` with its header only; add one row to `docs/hub/README.md`. Documentation only, no code. Take the exact line formats from the old watcher's source, not from memory. One commit.

## WHERE

- `docs/hub/watch-contract.md` (new)
- `docs/hub/watch-test-mapping.md` (new)
- `docs/hub/README.md` (one table row)

## Sources to read

- module docstrings: `src/mcp_coder/jenkins_tools/watch.py`, `watch_issues.py`, `watch_epic.py`, `watch_prs.py`;
- exact line formats: `say` in `watch.py`, `event_line` in `watch_epic.py`, `inspect_log` in `watch_labels.py`, and the `say(...)` / `print(...)` calls in `watch.py`;
- `.claude/skills/jenkins_watch/SKILL.md`, `.claude/skills/epic_run/watch_list_mode.md` (EVENT table, note table, exit codes);
- `docs/repository-setup/internal.md` (the `tools/jenkins_watch.py` row);
- `tools/jenkins_watch_follow.py` (`EVENT` / `RESULT` regexes);
- issues #1876 (options, name), #1899 (headless engine), #1872 / #1873 (failure excerpt, stall), via `github_issue_view`.

## WHAT — `docs/hub/watch-contract.md`

Style: short sections, tables over prose, like the other `docs/hub/*.md` files.

1. **Header:**
   - one paragraph: what this is (the spec for `mcp-coder watch`, a read-only front-end of `hub/core`), that the command name is a placeholder until #1876, and that #1876 tests each `WC-nn`;
   - links to epic #1879 and to issues #1875, #1876, #1899, #1872, #1873;
   - a line that `stalled` and the failure excerpt follow #1873 and #1872;
   - a line that the source paths are relative to `src/mcp_coder/`.
2. **Modes and entry sets** — table `Mode | Option | Watched rows | Ends on`:
   - `issue` (`--issue N [--repo NAME]`, repo from the git remote without `--repo`);
   - `issues` (`--issues N|owner/repo#N,...`, ends at the first entry's result);
   - `epic` (`--epic N [--issues …]`): children at a bot or follow-up label join and leave (issue decision 7); ends only on `done <epic>` or `jenkins-error`;
   - `all` (no issue): configured-repo rows with a running or newly finished executor build (issue decision 6).
   - Below the table, a "Coverage" line: executor jobs and configured repos only.
3. **Options** — table `Option | Status | Note`:
   - kept: `--issue`, `--issues`, `--epic`, `--repo`, `--idle`, `--stall` (→ `JenkinsSource` parameter, #1873), `--report`, `--output`, `--watch-only`, `--since`, `--log-dir`;
   - dropped: `--job`, `--limit`, `--interval`;
   - outside the watch: `--list`, `--inspect` (stay in `jenkins_tools`).
   - Include the defaults (`--idle 20`, `--stall 60`, `--report 120`), the fixed timers (`IDLE_MINUTES` 10 for the `--issue` `status-10` timeout, the 5-min `jenkins-error` window), and the `--log-dir` rule (issue decision 12), written into the contract as two cases:
     - a failed (finished) build: its log from `LogCache` (no new request), scanned for the `log:` block (#1872's excerpt), and saved;
     - a stalled build: the saved file is #1873's 20-line tail (`LogCache` stores finished builds only — #1876 decision 8, #1873 decision 9), not scanned;
     - no other build's log is saved or scanned; a build that finished before start has no log (#1872 decision 3).
4. **Line formats** — table `Line | Format | Printed when`, exact text from the source:
   - `RESULT:` (single, list with entries, `; listed HH:MM:SS` rules: all builds always, list mode when a listing ran; which results name no entry);
   - `EVENT:`;
   - `  label: <from> → <to>` — the log-scan line, no timestamp (issue decision 14): printed for every newly finished build whose `FinishedBuild.log_label` changes the label, successful builds included, independent of the `log:` scan;
   - `[HH:MM:SS] [<entry> ]label: <labels|none>` — the GitHub-read line (`watch.py`, on a label change seen in the issue read; `PR created` follows it at a `bots_follow_up` label): a separate row from the log-scan line, status **unchanged**;
   - `[HH:MM:SS] GitHub check failed: <error>; watching the builds only` and `[HH:MM:SS] GitHub check works again` (summary decision 4; changed text → its `WX-nn`);
   - the info lines `next:`, `note:`, `PR created`, `waiting:`, the waiting-build line, the `log:` scan block, and the `unresolved` finding lines. The per-entry `PR check failed` / `PR check works again` lines are dropped (summary decision 4) and get no format row, only their `WX-nn`.
   - Below the table, a line that these formats are unchanged (issue decision 10), that `tools/jenkins_watch_follow.py` matches `^\[\d\d:\d\d:\d\d\] RESULT: ` and `  label: `, and that a format changes only through a `WX-nn` row.
5. **Exit codes** — table `Exit | When`:
   - 0: every result except `jenkins-error`;
   - 3: `jenkins-error`; Jenkins not configured (before the engine starts). A `JENKINS` fact error on the first poll is no special case: it runs through the same 5-min front-end window as later errors and ends with `RESULT: jenkins-error` (a shorter outage at start is retried). Today an `Error:` on the first listing exits 3 at once without a `RESULT:` line → its own `WX-nn` row (accepted: the hub has no separate first listing);
   - 2: bad arguments; `--output` exists; no GitHub token, in every mode (summary decision 4); an entry in a repo without a `[coordinator.repos.*]` section or not in the issue cache (replaces `unwatched`, issue decision 11) — not on an issue-cache source error, which prints `GitHub check failed` and keeps watching;
   - 1: a crash.
6. **Deliberate differences** — table `ID | Old watcher | New watch | Why | Status`:
   - one `WX-nn` row per item of the issue's "Findings b" and per difference in its decisions 2, 8, 9, 11, 12 and 13 — except the unnamed waiting executor build, whose row step 2 adds after its check (summary decision 5);
   - one `WX-nn` row per effect of #1899's constraints (accepted): `LAUNCH_PREVIEW` off → no launch status rows, so `select_active` picks nothing from `status_rows` and `_launch_action` changes; launch toggles read from `hub.json` only at construction (later changes in a running hub window are not seen);
   - one `WX-nn` row for the start check (#1872 decision 3, accepted): a build that finished before start gets no log read, so no `log:` block, no `  label:` line, no saved log, and the label comes from the GitHub read; old: label from the newest build's log (`test_first_check_applies_the_label_of_the_newest_build`);
   - one `WX-nn` row for the first-poll Jenkins error (section 5, accepted);
   - Status is `accepted` or `engine change in #1876`, assigned by summary decision 5 (use its defaults);
   - the PR variant `(PR #N closed)` → `(no open PR)` is its own row (accepted);
   - one row each for the PR and GitHub outputs of summary decision 4: `(PR lookup ambiguous)` (engine change in #1876: typed PR reason), per-entry `PR check failed` / `works again` dropped (accepted), `GitHub check failed` / `works again` text and scope (accepted), no GitHub token → exit 2 (accepted);
   - the epic `EVENT: waiting` row names the hub text that replaces `running builds: epic E, executor job X` with both 0, and the busy-case text (summary decision 5), read from `hub/core/assess/jenkins_mismatch.py`.
7. **Scenarios** — a short intro with the table format (summary decision 2) and the info-line rule (summary decision 4). Then the subsections `Start and exit (any)`, `Single issue (issue)`, `All builds and --since (all)`, `List (issues)`, `Epic (epic)`, each with an empty table header `| ID | Mode | Given | When | Then | Diff |`. Steps 2 and 3 fill them.

## WHAT — `docs/hub/watch-test-mapping.md`

- Title and one paragraph: transitional, deleted by #1878; maps every `def test_` in `tests/jenkins_tools/test_watch*.py` to a `WC-nn` of `watch-contract.md` or to a drop reason.
- **Made from:** commit = `git rev_parse HEAD` now; count = number of `def test_` matches (`search_files(glob="tests/jenkins_tools/test_watch*.py", pattern="^\s*def test_")`). If it is not 315, write the actual number (summary decision 7).
- **Rules:** loop test → one row; helper tests → one grouped row per module (summary decision 6).
- **Reason codes** table: `internal`, `option`, `logs-only`, `kept`, `hub` with their meaning (summary decision 6).
- No per-file tables yet (steps 2 and 3).

## WHAT — `docs/hub/README.md`

One row in the documents table, after `open-decisions.md`:
`| [watch-contract.md](watch-contract.md) | Contract of mcp-coder watch: modes, line formats, exit codes, deliberate differences (WX-nn), scenarios (WC-nn) |`

## ALGORITHM

```
read issue #1875 decisions and findings
read the old watcher's docstrings and print calls for exact formats
write sections 1-6 of the contract, section 7 as empty tables
number differences WX-01.. in the order of "Findings b", then decisions
write the mapping header with HEAD and the counted functions
add the README row
```

## DATA

Markdown only. Difference rows: `| WX-nn | <old line or behaviour> | <new line or behaviour> | <reason, issue decision n> | accepted / engine change in #1876 |`.

## Done when

- Both files exist; the contract has sections 1–7, the mapping its header; the README has the row.
- Every "Findings b" item (except the unnamed waiting executor build), every difference from decisions 2, 8, 9, 11, 12 and 13, each #1899 effect, the start check, the first-poll Jenkins error and the PR / GitHub outputs of summary decision 4 have a `WX-nn` row with a status. The unnamed waiting executor build gets its row in step 2, after its check.
- One commit.
