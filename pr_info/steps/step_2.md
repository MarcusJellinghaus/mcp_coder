# Step 2: scenarios and mapping — single issue, all builds, `--since`, CLI, helpers

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, then `docs/hub/watch-contract.md` and `docs/hub/watch-test-mapping.md` (written in step 1). Implement step 2 only: read the test files listed below in full, add the scenarios they need to the contract's sections `Start and exit (any)`, `Single issue (issue)` and `All builds and --since (all)`, and add one mapping table per test file. Follow summary decisions 2–6 (scenario format, distinct behaviours, info lines, difference rule, mapping rules). Documentation only. One commit.

## WHERE

- `docs/hub/watch-contract.md` — scenario sections `Start and exit (any)`, `Single issue (issue)`, `All builds and --since (all)`; the unnamed-waiting-build `WX-nn` row if its check finds a difference; other new `WX-nn` rows only if a scenario finds a difference step 1 missed.
- `docs/hub/watch-test-mapping.md` — one `## <test file>` section per file below.

## Test files to read (all in `tests/jenkins_tools/`)

| File | Functions | Mapping |
|---|---|---|
| `test_watch.py` | 23 | one row each |
| `test_watch_github.py` | 23 | one row each |
| `test_watch_since.py` | 37 | 11 loop tests one row each; the 26 `look_back` / `watch_since` helper tests as three grouped rows: (a) 4 log-read tests `dropped` with the `WX-nn` of issue decision 2 (no log read): `test_unreadable_log_stops_search`, `test_label_search_stops_at_first_label`, `test_success_ending_on_failure_label_reported`, `test_older_failure_status_ignored_after_success`; (b) the 4 truncation tests (`test_truncation_warning_*`, `test_no_truncation_warning_*`) → the 50-build truncation scenario, noting the window changes from 100 to 50 builds (its `WX-nn`); (c) the other 18 → covered by the `--since` scenarios |
| `test_watch_log_cache.py` | 7 | one row each (mostly `internal`; log saving → the decision-12 scenario) |
| `test_watch_cli.py` | 25 | one row each; `--list` / `--inspect` tests → `kept` |
| `test_watch_output.py` | 1 | `kept` (`--list`) |
| `test_watch_labels.py` | 19 | 7 `inspect_log` tests: one grouped row `kept` (`--inspect`; #1876 decision 6); 12 label-helper tests (`decide`, `ignored_names`, `next_commands`, `timeout_result`): one grouped row → the covering `WC-nn` |
| `test_watch_labels_github.py` | 16 | one grouped row → `hub` (issue reads come from `IssueCacheSource`) plus the covering `WC-nn` |
| `test_watch_stuck.py` | 15 | one grouped row per reason: `test_waiting_executor_build_counts_as_own_step_queued` → the unnamed-waiting-build scenario (and its `WX-nn` if the check below finds a difference); `test_without_executor_job_the_first_result_stays` → `dropped` — the no-listing 10-min stuck, with its `WX-nn`; the other 13 → `hub`: `tests/jenkins_operations/test_label_mismatch.py`, `tests/hub/core/assess/test_jenkins_mismatch.py` |

Read the relevant old source alongside (`jenkins_tools/watch.py`, `watch_labels.py`, `watch_since.py`, `watch_stuck.py`) where a test's expected output is unclear.

## WHAT — scenarios to cover (minimum)

Number on from the highest `WC-nn` already in the contract (start at `WC-01`). One row per distinct behaviour. Several old tests may share a row.

- **Start and exit (any):** start check reports the newest build's bad end as `problem` — the build finished before start, so it gets no log read (#1872 decision 3): no `log:` block, no `  label:` line, no saved log; *Diff* = the start-check `WX-nn` from step 1; start check applies the label rule with the label from the GitHub read, not from the newest build's log (same `WX-nn`); `--watch-only` makes the first snapshot a baseline only (issue decision 4); Jenkins not configured → exit 3 without `RESULT:`; bad arguments / `--output` exists → exit 2; the `jenkins-error` 5-min window and a shorter outage retried; a Jenkins error on the first poll runs through the same window (its `WX-nn` from step 1); a GitHub source error (`IssueCacheSource` / `PrHealthSource`: rate limit, network) during the watch prints `[HH:MM:SS] GitHub check failed: <error>; watching the builds only`, Jenkins results keep coming, label results wait, and recovery prints `[HH:MM:SS] GitHub check works again` — no `RESULT:`, no exit (summary decision 4, its `WX-nn`); no GitHub token → exit 2 at start (its `WX-nn`).
- **Single issue (issue):**
  - `your-turn <label>` with its `next:` line;
  - `your-turn none` (no status label on two reads, issue decision 5);
  - blocker / ignore label → `your-turn`;
  - `done` on a merged label and on `closed`;
  - `stuck <label> (<reason>)` for M1 (with the `waiting:` line for a pickup label), for M3, and for M2 (accepted difference);
  - unnamed waiting executor build counts as the step queued (no `stuck`). Before writing this scenario and its status, read `hub/core/assess/jenkins_mismatch.py` (and the executor / queue facts it uses) to confirm whether the hub counts only queue items. If it does: add a `WX-nn` row, status `engine change in #1876`, noting that the change also alters M1 in the hub UI. If the hub already counts the unnamed build: no `WX-nn`, *Diff* `–`. Record the finding in the scenario's *Given* cell;
  - `problem` for failure, unstable, aborted, with the `log:` block and `  label:` line;
  - a successful build that ends on a new label prints `  label: <from> → <to>` and keeps watching — no `log:` block, no saved log. The "to" side is `FinishedBuild.log_label`, the "from" side the row's previous status (issue decision 14);
  - `stalled` (#1873 decision 6, `--stall`);
  - `idle`; `heartbeat` after `--report`;
  - `status-10` → `PR created`, then `your-turn` after 10 min unchanged (issue decision 9);
  - `--issue` without `--repo` (git remote, accepted difference).
- **All builds and --since (all):**
  - `; listed HH:MM:SS` on every `RESULT:`;
  - a human label prints and keeps watching; a failure label ends with `your-turn`;
  - `problem` / `stalled` name no build;
  - `--since` → `unresolved <n>` from the first snapshot without a log read (issue decision 2), with the finding lines;
  - nothing found keeps watching; running builds report when they finish;
  - the 50-build truncation warning;
  - `jenkins-error` keeps the last successful `listed`;
  - logs of failed and stalled builds saved to `--log-dir` (issue decision 12).

## HOW

- *Then* column: the exact lines in output order, each with `[HH:MM:SS]`, separated by `<br>`, then `exit N`. Info lines without a timestamp (`  label:`, the `log:` block) are written as printed, indent included; abbreviate a scan block to its first line plus `…`.
- Where the old output differs from the new, write the **new** output and put the `WX-nn` in *Diff*.
- Mapping row: `| test_name | WC-nn |` or `| test_name | dropped: <code> — <short note> |`. Grouped row: `| <n> helper tests (<module>) | covered by WC-…; <surviving test file> |`.

## ALGORITHM

```
for each test file in the table:
    read it in full
    for each test: find or add the scenario for its behaviour (new WC-nn only if distinct)
    write the file's mapping section (rows per test or grouped row)
check: each section's row count + grouped counts == the file's function count
```

## DATA

Markdown table rows only (formats in summary decision 2 and above).

## Done when

- The three scenario sections hold the minimum list above.
- The nine files above have mapping sections whose counts add up to their function counts (166 at planning).
- One commit.
