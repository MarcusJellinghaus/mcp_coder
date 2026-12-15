# Step 3: scenarios and mapping — list and epic mode; completeness check

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, then `docs/hub/watch-contract.md` and `docs/hub/watch-test-mapping.md` (steps 1 and 2). Implement step 3 only: read the test files listed below in full, add the scenarios they need to the contract's sections `List (issues)` and `Epic (epic)`, add one mapping table per test file, then run the completeness check at the end of this file and fix any gap. Follow summary decisions 2–6. Documentation only. One commit.

## WHERE

- `docs/hub/watch-contract.md` — scenario sections `List (issues)`, `Epic (epic)`; new `WX-nn` rows only if a scenario finds a difference steps 1–2 missed.
- `docs/hub/watch-test-mapping.md` — one `## <test file>` section per file below.

## Test files to read (all in `tests/jenkins_tools/`)

| File | Functions | Mapping |
|---|---|---|
| `test_watch_list.py` | 24 | one row each |
| `test_watch_prs.py` | 29 | 6 loop tests (`test_watch_*`) one row each; 23 helper tests as one grouped row (`watch_prs`) → the PR scenarios, `hub` (`PrHealthSource` tests) |
| `test_watch_cli_issues.py` | 7 | one row each |
| `test_watch_issues.py` | 26 | grouped rows (`watch_issues`) by reason, each with its count: (a) 4 `dropped: logs-only` — `test_entry_without_section_is_watched_by_labels_only`, `test_no_token_notes_and_has_no_repos`, `test_no_token_drops_entries_without_section`, `test_no_token_and_no_section_is_an_error` (note the no-token exit-2 `WX-nn`); (b) 10 helper tests → `internal` or `hub` (one grouped row per code, the hub row naming the covering hub test file), never exit-2: `test_waiting_is_true_while_a_build_waits`, `test_combined_pattern_is_an_anchored_alternation`, `test_combined_pattern_is_none_without_prefixes`, `test_entry_of_maps_by_prefix_and_issue`, `test_found_names_takes_the_last_found_lines`, `test_entry_read_at_is_none_before_a_read`, `test_entry_read_at_is_the_last_reads_time`, `test_one_repo_reads_all_its_issues`, `test_list_repo_checks_prs_single_repo_does_not`, `test_read_asks_for_always_then_current_entries_and_keeps_the_read`; (c) 1 `dropped: option` — `test_executor_job_section_else_job_else_none` (the `--job` fallback); (d) the other 11 (entry and `--repo` parsing: `test_entries_map_*`, `test_spaces_*`, `test_duplicates_*`, `test_section_keeps_*`, `test_repo_*`, `test_unknown_repo_*`, `test_bare_entry_*`, `test_bad_entry_text_*`, `test_skips_bad_sections`) → the argument and exit-2 scenarios (bad `--issues` / `--repo` arguments from step 2; entry without a section or not in the issue cache) |
| `test_watch_epic.py` | 33 | one grouped row (`watch_epic`) → the epic scenarios |
| `test_watch_epic_mode.py` | 10 | one row each |
| `test_watch_epic_mode_candidates.py` | 18 | one row each |
| `test_watch_epic_polls.py` | 2 | one row each |

Read the old source alongside (`jenkins_tools/watch_issues.py`, `watch_prs.py`, `watch_epic.py`) and `.claude/skills/epic_run/watch_list_mode.md` (the EVENT and Results tables) where the expected output is unclear.

## WHAT — scenarios to cover (minimum)

Number on from the highest `WC-nn` in the contract.

- **List (issues):**
  - one entry's human label → `RESULT: your-turn <entry> <label>; listed …`;
  - two entries failing in one poll name both; two failures of one entry name it once;
  - `stalled` and `done` naming the entry;
  - an entry's own `stuck` timer;
  - `status-10` never times out;
  - the PR variants `your-turn <entry> status-10:pr-created (no open PR)` (also for a merged PR, issue decision 8) and `(PR lookup ambiguous)` — *Diff* = its `WX-nn`, status `engine change in #1876` (typed PR reason from `PrHealth.branch_status`, summary decision 4); `(PR #N closed)` folded into `(no open PR)` (its `WX-nn`, accepted);
  - a failed PR read of one entry: no per-entry `PR check failed` / `PR check works again` line (accepted, its `WX-nn`); a `PrHealthSource` source error prints the `GitHub check failed` line of summary decision 4;
  - a waiting pickup entry does not hold `idle`;
  - `idle` and `heartbeat` name no entry;
  - `--since` names the unresolved entries;
  - an entry in a repo without a coordinator section, or not in the issue cache → exit 2 at start (replaces `unwatched`; its `WX-nn`);
  - negative case: an issue-cache source error at start gives no exit 2 — the start gate opens on a source error too, and the not-in-cache check needs a successful issue-cache poll (#1876 constraint "Start gate"; #1899). The watch prints `[HH:MM:SS] GitHub check failed: <error>; watching the builds only`, keeps watching, and runs the not-in-cache check after the first successful poll, which also prints `[HH:MM:SS] GitHub check works again` (summary decision 4);
  - a failing build that belongs to no entry is ignored.
- **Epic (epic):**
  - per-entry results as `EVENT: <name> <entry>[ <detail>]; listed …`, once per entry state;
  - `EVENT: waiting <entry> <label> (<reason>)` with the hub's executor text (accepted difference): one scenario for the case that was `running builds: epic 0, executor job 0` (the hub's "nothing running or queued" text, as named in the `WX-nn` row) and one for the busy case;
  - per-entry `EVENT: heartbeat <entry>` once per `--report`;
  - two stalled builds are two events;
  - `EVENT: unresolved <entry>` for `--since`;
  - a child joins at a bot or follow-up label and leaves after its `your-turn` / `done` event (issue decision 7);
  - `--watch-only` start shows joined labels without deciding;
  - `RESULT: done <epic>` when the epic closes or every candidate is closed or merged;
  - `RESULT: jenkins-error` still ends the watch;
  - no `idle` result (issue decision 3);
  - the `note: epic #N: no sub-issues found …` line;
  - an other-repo sub-issue included without `--issues` (accepted difference);
  - the merged-PR case as `EVENT: your-turn <entry> status-10:pr-created (no open PR)` instead of `EVENT: done … merged #<pr> into <base>` (issue decision 8).

## HOW

As in step 2: exact new lines with `[HH:MM:SS]` and `exit N` in *Then*, `<br>` between lines, `WX-nn` in *Diff* where old and new differ; mapping row and grouped-row formats from summary decision 6.

## ALGORITHM

```
for each test file in the table:
    read it in full
    for each test: find or add the scenario for its behaviour
    write the file's mapping section
run the completeness check below; fix every gap in this step
```

## Completeness check (last part of this step)

1. Each result type has at least one scenario: `your-turn`, `done`, `stuck`, `problem`, `stalled`, `idle`, `heartbeat`, `jenkins-error`, `unresolved`, plus the exit-2 replacement of `unwatched`. Each mode `issue`, `issues`, `epic`, `all` has at least one scenario.
2. Each info line of summary decision 4 appears in at least one *Then* cell.
3. Every `WX-nn` used in a *Diff* cell has a row in the differences table; every `WX-nn` row has a status (`accepted` / `engine change in #1876`).
4. The mapping has a section for each of the 17 files. Its rows plus grouped counts equal the function count recorded in the mapping header (315 at planning). Recount with `search_files(glob="tests/jenkins_tools/test_watch*.py", pattern="^\s*def test_")`.
5. Every `WC-nn` named in the mapping exists in the contract.
6. Both files are under 750 lines (`check_file_size(max_lines=750)`). If one is over, split it by section into a second file in `docs/hub/` and link it from the first.

## DATA

Markdown table rows only.

## Done when

- The two scenario sections hold the minimum list above.
- The completeness check passes in full.
- One commit.
