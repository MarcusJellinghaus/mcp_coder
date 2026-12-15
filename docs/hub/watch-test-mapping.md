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
| `option` | An option that was removed: `--job`, `--limit`, `--interval` (WX-25) |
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
| 4 helper tests (`look_back` log reads: `test_unreadable_log_stops_search`, `test_label_search_stops_at_first_label`, `test_success_ending_on_failure_label_reported`, `test_older_failure_status_ignored_after_success`) | dropped: WX-19 — `--since` reads no log (issue decision 2) |
| 4 helper tests (`look_back` truncation: `test_truncation_warning_oldest_inside_window`, `test_truncation_warning_oldest_started_two_hours_before`, `test_no_truncation_warning_oldest_four_hours_before`, `test_no_truncation_warning_below_limit`) | covered by WC-47; the limit changes from 100 to 50 builds (WX-18) |
| 18 helper tests (`look_back`, `names=`: window, clock time, grouping, finding and summary lines) | covered by WC-44, WC-45, WC-46 |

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
| `test_epic_setup_error_exits_2` | WC-16 |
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
| 12 helper tests (`decide`, `ignored_names`, `next_commands`, `timeout_result`) | covered by WC-18 to WC-26, WC-33, WC-34 |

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
