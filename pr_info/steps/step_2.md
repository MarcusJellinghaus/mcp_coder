# Step 2: scenarios and mapping — single issue, all builds, `--since`, CLI, helpers

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, then `docs/hub/watch-contract.md` and `docs/hub/watch-test-mapping.md` (written in step 1). Implement step 2 only: read the test files listed below in full, add the scenarios they need to the contract's sections `Start and exit (any)`, `Single issue (issue)` and `All builds and --since (all)`, and add one mapping table per test file. Follow summary decisions 2–6 (scenario format, distinct behaviours, info lines, difference rule, mapping rules). Documentation only. One commit.

## WHERE

- `docs/hub/watch-contract.md` — scenario sections `Start and exit (any)`, `Single issue (issue)`, `All builds and --since (all)`; new `WX-nn` rows only if a scenario finds a difference step 1 missed.
- `docs/hub/watch-test-mapping.md` — one `## <test file>` section per file below.

## Test files to read (all in `tests/jenkins_tools/`)

| File | Functions | Mapping |
|---|---|---|
| `test_watch.py` | 23 | one row each |
| `test_watch_github.py` | 23 | one row each |
| `test_watch_since.py` | 37 | 11 loop tests one row each; 26 `look_back` / `watch_since` helper tests as one grouped row |
| `test_watch_log_cache.py` | 7 | one row each (mostly `internal`; log saving → the decision-12 scenario) |
| `test_watch_cli.py` | 25 | one row each; `--list` / `--inspect` tests → `kept` |
| `test_watch_output.py` | 1 | `kept` (`--list`) |
| `test_watch_labels.py` | 19 | 7 `inspect_log` tests: one grouped row `kept` (`--inspect`; #1876 decision 6); 12 label-helper tests (`decide`, `ignored_names`, `next_commands`, `timeout_result`): one grouped row → the covering `WC-nn` |
| `test_watch_labels_github.py` | 16 | one grouped row → `hub` (issue reads come from `IssueCacheSource`) plus the covering `WC-nn` |
| `test_watch_stuck.py` | 15 | one grouped row → `hub`: `tests/jenkins_operations/test_label_mismatch.py`, `tests/hub/core/assess/test_jenkins_mismatch.py` |

Read the relevant old source alongside (`jenkins_tools/watch.py`, `watch_labels.py`, `watch_since.py`, `watch_stuck.py`) where a test's expected output is unclear.

## WHAT — scenarios to cover (minimum)

Number on from the highest `WC-nn` already in the contract (start at `WC-01`). One row per distinct behaviour. Several old tests may share a row.

- **Start and exit (any):** start check reports the newest build's bad end as `problem`; start check applies the label rule; `--watch-only` makes the first snapshot a baseline only (issue decision 4); Jenkins not configured → exit 3 without `RESULT:`; bad arguments / `--output` exists → exit 2; the `jenkins-error` 5-min window and a shorter outage retried.
- **Single issue (issue):**
  - `your-turn <label>` with its `next:` line;
  - `your-turn none` (no status label on two reads, issue decision 5);
  - blocker / ignore label → `your-turn`;
  - `done` on a merged label and on `closed`;
  - `stuck <label> (<reason>)` for M1 (with the `waiting:` line for a pickup label), for M3, and for M2 (accepted difference);
  - unnamed waiting executor build counts as the step queued (no `stuck`; its `WX-nn`);
  - `problem` for failure, unstable, aborted, with the `log:` block and `  label:` line;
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
