# Watch test mapping

Transitional: #1878 deletes this file together with the old watcher and its tests. It maps every `def test_` in `tests/jenkins_tools/test_watch*.py` to a scenario `WC-nn` of [watch-contract.md](watch-contract.md), or to a drop reason.

**Made from:** commit `9b49d48607b0bd8436b4f54ce946d0b9d8b2125e`; 315 test functions in 17 files (`def test_` matches; parametrized items count once).

## Rules

- **Loop test** — drives `watch()`, `main()` or `run()` of the old watcher: one row, `test name | WC-nn` or `dropped: <code>[ — note]`.
- **Helper tests** — tests of a pure helper: one grouped row per helper module, `<n> helper tests (<module>) | covered by WC-… / surviving test file`. A module whose tests split by reason gets one grouped row per reason, each with its own count.

## Reason codes

| Code | Meaning |
|---|---|
| `internal` | A timing, caching or download detail of the old loop with no output of its own |
| `option` | An option that was removed: `--job`, `--limit`, `--interval` (WX-25); in epic mode also `--issues`, `--watch-only`, `--since` (WX-44) |
| `logs-only` | A no-token, no-section or not-in-cache entry (issue decision 11; WX-12, WX-23, WX-33) |
| `kept` | `--list` / `--inspect`, which stay in `jenkins_tools` (#1876 decision 6; #1878 decides their place) |
| `hub` | The hub's own tests cover it; the row names the file |

## test_watch.py

| Test | Maps to |
|---|---|
| `test_label_of_a_human_step_is_your_turn_with_next_commands` | WC-18 |
| `test_bot_label_keeps_watching` | WC-33 |
| `test_problem_wins_over_the_label` | WC-32 |
| `test_first_check_applies_the_label_of_the_newest_build` | WC-02 (label from the GitHub read, WX-28) |
| `test_watch_only_skips_the_label_of_the_newest_build` | WC-03 |
| `test_merged_label_is_done` | WC-24 |
| `test_all_builds_prints_a_human_label_and_keeps_watching` | WC-41 |
| `test_all_builds_ends_on_a_failure_label` | WC-42 |
| `test_failed_build_is_a_problem_and_its_log_is_scanned` | WC-40 |
| `test_newest_build_failed_is_reported_at_once` | WC-01 (no log read, WX-28) |
| `test_older_failure_while_a_build_runs_keeps_watching` | WC-01 |
| `test_newest_build_succeeded_keeps_watching` | WC-04 |
| `test_watch_only_skips_the_initial_check` | WC-05 |
| `test_unstable_and_aborted_are_problems` | WC-40 |
| `test_success_keeps_watching_until_idle` | WC-41 (no `log:` block, WX-24) |
| `test_new_build_keeps_watching` | WC-40 |
| `test_log_without_new_output_for_stall_minutes_is_stalled` | WC-43 |
| `test_growing_log_is_not_stalled_and_reports_a_heartbeat` | WC-37 |
| `test_stall_clock_restarts_when_the_log_grows` | dropped: internal — stall detection is `JenkinsSource`'s (#1873) |
| `test_running_build_log_is_only_downloaded_every_few_minutes` | dropped: internal |
| `test_no_heartbeat_while_nothing_runs` | WC-04 |
| `test_jenkins_errors_for_five_minutes_end_the_watch` | WC-11 |
| `test_shorter_jenkins_outage_is_retried` | WC-12 |

## test_watch_github.py

| Test | Maps to |
|---|---|
| `test_bot_label_unchanged_after_its_build_is_stuck` | WC-26 |
| `test_waiting_pickup_label_prints_once_and_goes_idle` | WC-27 |
| `test_waiting_executor_build_holds_the_pickup_label` | WC-31 |
| `test_dispatch_label_after_its_build_ended_is_stuck_m3` | WC-29 |
| `test_build_ending_on_its_start_label_is_not_stuck` | WC-27 |
| `test_pr_created_then_review_comments_on_github_is_your_turn` | WC-33 |
| `test_pr_created_unchanged_is_your_turn_when_the_timer_fires` | WC-34 |
| `test_github_read_after_a_build_decides` | WC-25, WC-24, WC-23, WC-20, WC-22 (one per parameter) |
| `test_open_native_blocker_on_a_bot_pickup_label_is_your_turn` | WC-21 |
| `test_lagging_read_keeps_the_log_label_with_its_ignore_labels_and_state` | dropped: hub — `tests/hub/core/sources/test_jenkins_finished.py` (log-label overlay until a read after the build end) |
| `test_lagging_read_does_not_override_a_bot_label` | dropped: hub — `tests/hub/core/sources/test_jenkins_finished.py`; the result is WC-26 |
| `test_no_status_label_in_two_reads_is_your_turn_none` | WC-19 |
| `test_no_status_label_in_one_read_keeps_watching` | WC-19 |
| `test_lagging_empty_read_does_not_count_towards_none` | dropped: hub — `tests/hub/core/sources/test_jenkins_finished.py`; the count is WC-19 |
| `test_build_starting_when_the_timer_fires_keeps_watching` | WC-38 |
| `test_failing_read_warns_once_and_falls_back_to_idle` | WC-15 |
| `test_failing_reads_never_end_in_jenkins_error` | WC-15 |
| `test_good_read_after_a_failure_uses_github_again` | WC-14 |
| `test_no_retry_read_while_a_build_runs` | WC-38 |
| `test_no_read_while_the_first_build_runs` | WC-38 (the `label:` line now prints while the build runs, WX-36) |
| `test_watch_only_reads_after_five_minutes` | WC-03 |
| `test_issue_without_builds_is_decided_by_the_read_at_start` | WC-02 |
| `test_first_check_reads_github_before_deciding` | WC-02 |

## test_watch_since.py

| Test | Maps to |
|---|---|
| `test_watch_since_reports_unresolved_issues` | WC-44 |
| `test_watch_since_lists_100_builds_first_then_the_limit` | dropped: option — `--limit` is gone; the hub lists 50 builds (WX-18, WX-25) |
| `test_watch_since_running_build_fails_in_the_next_poll` | WC-46 |
| `test_watch_since_nothing_found_keeps_watching` | WC-45 |
| `test_watch_since_restarts_the_idle_timer` | WC-45 |
| `test_watch_since_restarts_the_report_timer` | WC-45 |
| `test_watch_since_with_watch_only_still_looks_back` | WC-44 |
| `test_all_builds_problem_names_the_listing_time` | WC-40 |
| `test_jenkins_error_keeps_the_last_successful_listing_time` | WC-48 |
| `test_listing_dropped_by_a_failed_log_check_keeps_the_previous_listing_time` | dropped: internal — no per-poll log check |
| `test_build_finishing_during_the_listing_is_found_after_a_restart` | WC-48 |
| 2 helper tests (`look_back` log reads: `test_unreadable_log_stops_search`, `test_label_search_stops_at_first_label`) | dropped: WX-19 — `--since` reads no log (issue decision 2) |
| 1 helper test (`look_back`: `test_success_ending_on_failure_label_reported`) | WC-95 — the failure label now comes from the GitHub label as `your-turn` (WX-19) |
| 1 helper test (`look_back` status: `test_older_failure_status_ignored_after_success`) | WC-45 — a newest `success` resolves older `failure` / `aborted` builds |
| 4 helper tests (`look_back` truncation: `test_truncation_warning_oldest_inside_window`, `test_truncation_warning_oldest_started_two_hours_before`, `test_no_truncation_warning_oldest_four_hours_before`, `test_no_truncation_warning_below_limit`) | covered by WC-47; the limit changes from 100 to 50 builds (WX-18) |
| 1 helper test (`look_back`: `test_not_built_newest_ignored`) | WC-92 |
| 2 helper tests (`look_back` window end: `test_started_before_window_ended_inside_counts`, `test_ended_before_window_ignored`) | WC-93 (end from `JenkinsCell` start plus duration, WX-19) |
| 2 helper tests (`look_back`: `test_success_of_other_issue_does_not_resolve`, `test_unmatched_names_ignored`) | WC-94 |
| 13 helper tests (`look_back`, `names=`: `test_failed_issue_reported_running_issue_skipped`, `test_newer_success_resolves_failure`, `test_aborted_newest_reported`, `test_clock_time_window`, `test_clock_time_later_than_now_is_yesterday`, `test_clock_time_summary_names_window_start`, `test_unnamed_running_build_noted`, `test_summary_line_names_start_and_issue_count`, `test_finding_line_names_repo_issue_job_and_number`, `test_two_findings_come_last`, `test_names_label_the_finding_lines`, `test_names_not_covering_a_group_keep_the_default_line`, `test_names_none_matches_a_call_without_names`) | covered by WC-44, WC-45, WC-46, WC-62 |

## test_watch_log_cache.py

| Test | Maps to |
|---|---|
| `test_finished_build_log_is_fetched_once` | WC-40 (log from `LogCache`, no second download) |
| `test_running_build_log_is_never_cached` | dropped: internal — `tests/jenkins_operations/test_log_cache.py` |
| `test_build_without_a_result_is_not_cached` | dropped: internal — `tests/jenkins_operations/test_log_cache.py` |
| `test_output_is_the_same_with_and_without_a_cache` | WC-40 (saved file from `LogCache`) |
| `test_look_back_reads_through_the_cache` | dropped: WX-19 — `--since` reads no log |
| `test_main_passes_the_log_cache_to_the_watch` | dropped: internal |
| `test_inspect_opens_no_log_cache` | dropped: kept |

## test_watch_cli.py

| Test | Maps to |
|---|---|
| `test_inspect_option_scans_one_build_and_exits` | dropped: kept |
| `test_inspect_option_without_a_build_name_uses_the_number` | dropped: kept |
| `test_list_option_prints_the_issues_builds_oldest_first` | dropped: kept |
| `test_inspect_option_takes_several_builds` | dropped: kept |
| `test_inspect_option_exits_3_when_a_log_cannot_be_read` | dropped: kept |
| `test_every_watch_result_exits_0` | the `exit 0` of every result scenario, e.g. WC-01, WC-04, WC-18, WC-26, WC-36, WC-37, WC-44 |
| `test_github_note_is_printed_and_the_watch_runs_on_logs` | dropped: logs-only — WX-11, WX-12; now WC-17, WC-39 |
| `test_github_check_is_passed_to_the_watch` | dropped: internal |
| `test_inspect_does_not_set_up_the_github_check` | dropped: kept |
| `test_default_interval_is_15_seconds` | dropped: option — `--interval` (WX-25) |
| `test_jenkins_error_result_exits_3` | WC-11 |
| `test_since_is_passed_to_the_watch` | WC-44, WC-45 |
| `test_repo_is_passed_to_the_watch` | WC-39 |
| `test_bad_since_exits_2` | WC-07 (the `--list` / `--inspect` cases: kept) |
| `test_repo_without_issue_exits_2` | WC-07 |
| `test_epic_outside_watch_mode_or_with_issue_exits_2` | WC-07 (the `--list` / `--inspect` cases: kept) |
| `test_repo_with_epic_passes_the_repo_check` | WC-07 |
| `test_epic_sets_up_the_epic_and_passes_it_to_the_watch` | dropped: internal — set-up wiring; the epic `note:` line is in the Epic scenarios |
| `test_epic_setup_error_exits_2` | WC-16, WC-70 |
| `test_inspect_without_job_exits_2` | dropped: kept |
| `test_blank_token_exits_3` | WC-06 |
| `test_output_copies_stdout_to_a_new_file` | WC-10 |
| `test_output_to_an_existing_file_exits_2` | WC-09 |
| `test_output_is_for_watch_mode_only` | dropped: kept |
| `test_run_sets_up_the_process_then_exits_with_mains_code` | dropped: internal |

## test_watch_output.py

| Test | Maps to |
|---|---|
| `test_list_option_shows_the_duration` | dropped: kept — `--list` |

## test_watch_labels.py

| Test | Maps to |
|---|---|
| 7 helper tests (`inspect_log`) | dropped: kept — `--inspect` (#1876 decision 6); the `log:` block of WC-32 and WC-40 is #1872's excerpt |
| 12 helper tests (`decide`, `ignored_names`, `next_commands`, `timeout_result`) | covered by WC-18 to WC-26, WC-33, WC-34; the label rule ignores the `ignore_status` selector, assignment and sessions: WC-89 (WX-05), WC-90 (WX-06), WC-91 (WX-07) |

## test_watch_labels_github.py

| Test | Maps to |
|---|---|
| 16 helper tests (`GitHubCheck.read`, `read_issues`, `github_setup`, `waiting_build`) | dropped: hub — `tests/hub/core/sources/test_issue_cache.py` (issue reads come from `IssueCacheSource`); covered by WC-14, WC-15, WC-16, WC-17, WC-21, WC-31, WC-39 |

## test_watch_stuck.py

| Test | Maps to |
|---|---|
| `test_waiting_executor_build_counts_as_own_step_queued` | WC-31 (engine change, WX-35) |
| `test_without_executor_job_the_first_result_stays` | dropped: logs-only — no-listing 10-min `stuck` (WX-10); a section without `executor_job_path` exits 2 (WX-12) |
| 13 helper tests (`stuck_check`, `_finished`) | dropped: hub — `tests/jenkins_operations/test_label_mismatch.py`, `tests/hub/core/assess/test_jenkins_mismatch.py`; covered by WC-26, WC-27, WC-29 |

## test_watch_list.py

| Test | Maps to |
|---|---|
| `test_human_label_of_one_entry_is_your_turn_naming_it` | WC-49 |
| `test_failures_of_two_entries_in_one_poll_name_both` | WC-50 |
| `test_two_failures_of_one_entry_name_it_once` | WC-50 |
| `test_stalled_build_names_its_entry` | WC-51 |
| `test_closed_issue_is_done_naming_it` | WC-52 |
| `test_read_applies_only_to_an_entry_without_a_running_build` | WC-53 |
| `test_stuck_uses_the_entrys_own_timer` | WC-54 |
| `test_reads_every_two_minutes` | dropped: internal — `IssueCacheSource` keeps its own interval (issue decision 13) |
| `test_pr_created_never_times_out_and_merged_is_done` | WC-55 |
| `test_waiting_build_is_checked_only_when_m1_fires` | WC-31 (engine change, WX-35) |
| `test_label_in_a_working_repo_blocks_idle` | WC-54 (a bot label holds `idle` until M1) |
| `test_waiting_pickup_does_not_hold_idle_next_to_a_watched_label` | WC-60 |
| `test_only_waiting_pickups_go_idle` | WC-60 |
| `test_label_in_a_failing_repo_does_not_block_idle` | WC-66 (WX-37) |
| `test_entry_missing_from_the_cache_is_noted_once` | WC-64 (exit 2 instead of the note, WX-12) |
| `test_missing_entry_with_a_log_label_is_not_stuck_and_goes_idle` | dropped: logs-only — a not-in-cache entry exits 2 (WX-12) |
| `test_unowned_failing_build_is_ignored` | WC-67 |
| `test_owned_failure_next_to_an_unowned_one_names_only_its_entry` | WC-50 |
| `test_no_entry_with_a_section_watches_labels_without_listing` | WC-63 (exit 2, WX-23, WX-34) |
| `test_no_section_and_not_in_the_cache_is_unwatched_at_once` | WC-63 (no `unwatched`, WX-23) |
| `test_unwatched_entry_next_to_a_watched_one_is_only_noted` | WC-63 |
| `test_read_failure_names_the_repo_once_with_the_list_interval` | WC-66 (WX-37) |
| `test_since_names_the_unresolved_entries` | WC-62 |
| `test_start_check_judges_each_entrys_newest_build` | WC-68 |

## test_watch_prs.py

| Test | Maps to |
|---|---|
| `test_watch_merged_pr_is_done` | WC-56 (`your-turn … (no open PR)`, WX-21) |
| `test_watch_no_open_pr_is_your_turn_without_next` | WC-57 |
| `test_watch_prints_pr_check_lines_and_goes_on` | WC-59 (no per-entry line, WX-31) |
| `test_watch_rate_limit_fails_the_repo_read` | WC-59 |
| `test_watch_entry_with_running_build_is_not_checked` | WC-53 |
| `test_watch_closed_issue_wins_over_verdict` | WC-52 |
| 23 helper tests (`watch_prs`: `check_prs`, `head_matches`, `follow_up_label`, `pr_decision`) | dropped: hub — `tests/hub/core/sources/test_pr_health.py` (PR reads come from `PrHealthSource`); covered by WC-56, WC-57, WC-58, WC-59 |

## test_watch_cli_issues.py

| Test | Maps to |
|---|---|
| `test_issues_with_issue_list_or_inspect_exits_2` | WC-07 (the `--list` / `--inspect` cases: kept) |
| `test_repo_with_issues_is_passed_to_setup_issues` | WC-69 |
| `test_setup_issues_error_exits_2_before_the_client` | WC-70 |
| `test_since_help_mentions_issues` | WC-62 (`--since` in mode `issues`) |
| `test_issues_with_since_runs_the_list_watch` | WC-62 |
| `test_notes_are_printed_before_the_watch_and_copied_to_output` | WC-10 (the no-section note is gone: exit 2, WC-63) |
| `test_jenkins_error_with_issues_exits_3` | WC-11 |

## test_watch_issues.py

| Test | Maps to |
|---|---|
| 4 helper tests (`watch_issues` no-section / no-token: `test_entry_without_section_is_watched_by_labels_only`, `test_no_token_notes_and_has_no_repos`, `test_no_token_drops_entries_without_section`, `test_no_token_and_no_section_is_an_error`) | dropped: logs-only — no section → exit 2 (WC-63, WX-23); no GitHub token → exit 2 in every mode (WC-16, WX-33) |
| 4 helper tests (`watch_issues` reads and waiting build: `test_waiting_is_true_while_a_build_waits`, `test_one_repo_reads_all_its_issues`, `test_read_asks_for_always_then_current_entries_and_keeps_the_read`, `test_list_repo_checks_prs_single_repo_does_not`) | dropped: hub — `tests/hub/core/sources/test_jenkins.py` (`JenkinsExecutors.waiting`), `tests/hub/core/sources/test_issue_cache.py` (issue reads per repo), `tests/hub/core/sources/test_pr_health.py` (PR checks) |
| 6 helper tests (`watch_issues` internals: `test_entry_read_at_is_none_before_a_read`, `test_entry_read_at_is_the_last_reads_time`, `test_combined_pattern_is_an_anchored_alternation`, `test_combined_pattern_is_none_without_prefixes`, `test_entry_of_maps_by_prefix_and_issue`, `test_found_names_takes_the_last_found_lines`) | dropped: internal — read times, the name pattern and the build-to-entry mapping of the old loop; the hub maps builds to issues itself |
| 1 helper test (`watch_issues`: `test_executor_job_section_else_job_else_none`) | dropped: option — the `--job` fallback (WX-25); executor jobs come from the sections |
| 11 helper tests (`watch_issues` entry and `--repo` parsing: `test_entries_map_to_sections_case_insensitively`, `test_spaces_and_empty_items_are_ignored`, `test_duplicates_count_once_with_the_first_spelling`, `test_section_keeps_its_url_and_hostname`, `test_repo_names_the_section_of_bare_entries`, `test_repo_wins_over_another_section_with_the_same_url`, `test_repo_without_section_or_url_is_an_error`, `test_unknown_repo_is_fine_without_bare_entries`, `test_bare_entry_without_origin_is_an_error`, `test_bad_entry_text_is_an_error`, `test_skips_bad_sections`) | covered by WC-69, WC-70, WC-63, WC-64, WC-17 |

## test_watch_epic.py

| Test | Maps to |
|---|---|
| 33 helper tests (`watch_epic`: `candidates`, `setup_epic`, `rebuild`, `join_builds`, `fresh`, `report`, `event_line`, `heartbeat_key`, `waiting_key`, `waiting_detail`, `unseen`, `no_news`) | covered by WC-71 to WC-88 (without WC-78 and WC-80, removed with `--since` / `--watch-only` in epic mode, WX-44); the no-token error by WC-16, the setup errors by WC-07 and WC-70 |

## test_watch_epic_mode.py

| Test | Maps to |
|---|---|
| `test_your_turn_is_an_event_once_and_the_watch_goes_on` | WC-71 |
| `test_a_new_failing_build_gives_a_second_problem` | WC-72 |
| `test_problems_of_two_entries_in_one_poll_are_two_events` | WC-72 |
| `test_two_stalled_builds_are_two_events_each_once` | WC-73 |
| `test_heartbeat_once_per_report_interval_from_the_build_start` | WC-74 |
| `test_waiting_once_per_wait_with_both_running_counts` | WC-76 (hub reason instead of the running counts, WX-14); both 0: WC-75 |
| `test_failed_job_listing_skips_waiting_and_the_poll_goes_on` | dropped: internal — no separate executor-job listing for the running counts (WX-14); a Jenkins error fails the whole `JenkinsSource` poll |
| `test_job_listing_failing_for_long_is_no_jenkins_error` | dropped: internal — as above; a Jenkins error never ends epic mode (WC-83, WX-43) |
| `test_no_idle_or_unwatched_result_in_epic_mode` | WC-84 (a sub-issue without a section is no member, WX-16) |
| `test_jenkins_error_still_ends_the_epic_watch` | WC-83 (the outage no longer ends epic mode: `jenkins-down` / `jenkins-back`, WX-43) |

## test_watch_epic_mode_candidates.py

| Test | Maps to |
|---|---|
| `test_repos_are_read_before_the_first_listing` | dropped: internal — order of reads and listings; sources keep their own intervals (issue decision 13) |
| `test_a_read_joins_a_candidate_without_a_restart` | WC-79 |
| `test_a_new_failing_build_of_a_candidate_joins_it_as_a_problem` | WC-72 |
| `test_an_entry_leaves_after_your_turn_and_rejoins_at_a_bot_label` | WC-79 |
| `test_a_rejoined_entry_back_at_the_same_human_label_leaves_silently` | WC-79 |
| `test_watch_only_start_shows_joined_labels_without_deciding` | dropped: option — no `--watch-only` in epic mode (WC-07, WX-44); each start re-sends the current decision state (WX-46) |
| `test_watch_only_decides_the_joined_labels_at_the_first_due_read` | dropped: option — as above |
| `test_start_without_watch_only_decides_the_joined_labels` | WC-88 (label results of joined members follow the start read; WX-38) |
| `test_an_entry_no_longer_a_candidate_leaves_silently` | WC-79 |
| `test_events_of_current_entries_come_before_the_rebuild` | WC-79 |
| `test_reads_when_due_while_every_entry_has_a_running_build` | dropped: internal — `IssueCacheSource` keeps its own interval (issue decision 13) |
| `test_an_old_failure_entering_the_listing_with_a_new_pattern_is_no_problem` | WC-72 |
| `test_no_candidates_list_with_a_pattern_matching_nothing` | WC-85 |
| `test_done_when_the_epic_closes` | WC-81 |
| `test_done_when_every_candidate_is_closed_or_merged` | WC-82 |
| `test_since_findings_are_unresolved_events_and_the_watch_goes_on` | dropped: option — no `--since` in epic mode (WC-07, WX-44) |
| `test_since_names_matching_no_open_candidate_print_no_result` | dropped: option — as above |
| `test_a_status_change_of_a_left_candidates_build_does_not_rejoin_it` | WC-88 (the label result waits for the build, WX-38) |

## test_watch_epic_polls.py

| Test | Maps to |
|---|---|
| `test_a_new_failing_build_of_a_watched_entry_after_a_pattern_change_is_a_problem` | WC-72 (no name pattern in the hub) |
| `test_after_a_stuck_timeout_the_waiting_check_waits_for_the_timer` | dropped: logs-only — no-listing 10-min `stuck` of an entry without a section (WX-10) |
