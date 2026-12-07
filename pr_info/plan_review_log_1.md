# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

pr_info/steps/step_1.md:61 — high — The plan says to leave `tests/hub/ui/test_window_chrome.py` as is, but `test_no_launch_disables_only_launch_toggles` (lines 161-163) treats every toggle except `"interactive"` as enabled. The new real `launch_interactive` toggle (key `launch.interactive`) is disabled under `--no-launch`, so the test fails. Step 1 must change the test, e.g. exclude keys that `locked_by_no_launch` locks.
pr_info/steps/step_1.md:14 — high — Step 1 does not update `tests/hub/ui/test_repo_dialog.py`. `test_settings_menu_opens_the_repo_dialog` (line 105) asserts `set(dialog.widgets) == {(A, "show"), (B, "show")}`, which breaks once `INTERACTIVE` and `AUTO_MERGE` are registered. That test and `test_show_checkbox_reflects_and_writes_the_setting` also use the real `REPO_SETTINGS` without patching, so `_auto_merge_value` reads the developer's real config.toml through `get_config_values`. Step 1 must update the assertion and patch `settings_ui.get_config_values` in those tests.
pr_info/steps/summary.md:170 — medium — The per-step checks leave out `hub_ui_integration`, and `step_9.md:8` runs only the new UI file. Steps that change real registries (1 toggles/settings, 4 contributor, 5 footer, 7/8 actions) can break existing `tests/hub/ui` tests without any step noticing. Run `tests/hub/ui` under the `hub_ui_integration` marker in those steps, or at least in step 9.
pr_info/steps/summary.md:95 — low — The plan drops the issue's decision to extract a single-issue launch helper in `workflows/vscodeclaude` and calls `process_eligible_issues` instead. That is behaviour-equivalent and simpler, but it overrides an entry in the issue's Decisions table, so the issue text (Plan step 5, Decisions, Constraints) should be updated or the change confirmed.
pr_info/steps/step_3.md:113 — low — When `ctx.stop` is set, the cycle returns an empty `CycleResult()`. The engine merges cycle results by replacing earlier ones (`replace_globals=True`, row facts replaced), so this wipes the previous `LAUNCH_OUTCOMES` and `LAUNCH_CAPACITY` and the footer switches to "sessions –". If that is not wanted, carry the previous capacity fact over, as the rate-limit path does.
pr_info/steps/step_8.md:61 — low — `open_session` holds `DETECTION_LOCK` (via `session_change_locks()`) for the whole launch, including git clone and setup. Nothing in that path runs detection, so the `sessions` source is blocked for minutes on a manual Open. The issue only asks for the sessions lock here; `DETECTION_LOCK` is needed only for the delete action's re-assessment.
pr_info/steps/step_5.md:41 — low — A rate-limited cycle run comes back as a `CycleResult` with `last_error=None`, so the tooltip reads "ok" for a run that stopped on a rate limit. The issue wants the footer to show the last run's result; the tooltip should say the run was rate-limited, e.g. from `snapshot.paused_until`.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 61), stop leaving tests/hub/ui/test_window_chrome.py as is. Add an instruction to update `test_no_launch_disables_only_launch_toggles` (lines 161-163) so it expects every toggle that `locked_by_no_launch` locks to be disabled under `--no-launch`, including the new `launch.interactive` toggle. The test must no longer hard-code `"interactive"` as the only exception.
- In pr_info/steps/step_1.md (around line 14), add updates to tests/hub/ui/test_repo_dialog.py. (a) Change the assertion in `test_settings_menu_opens_the_repo_dialog` (line 105) so it expects the widgets added by the newly registered `INTERACTIVE` and `AUTO_MERGE` repo settings. (b) Patch `settings_ui.get_config_values` in that test and in `test_show_checkbox_reflects_and_writes_the_setting`, so `_auto_merge_value` never reads the developer's real config.toml.
- In pr_info/steps/step_9.md (around line 8) and the per-step checks in pr_info/steps/summary.md (around line 170), add a run of the whole `tests/hub/ui` directory under the `hub_ui_integration` marker. At minimum this goes in step 9, so that changes to the real toggle, settings, contributor, footer and action registries are checked against the existing hub UI tests.
- In pr_info/steps/step_3.md (around line 113), change the `ctx.stop` early return. It must not return an empty `CycleResult()` that wipes the previous `LAUNCH_OUTCOMES`/`LAUNCH_CAPACITY` facts. Carry the previous capacity fact over, as the rate-limit path does, so the footer does not fall back to "sessions –".
- In pr_info/steps/step_8.md (around line 61), change `open_session` so it holds only the sessions lock for the launch, not `session_change_locks()`. `DETECTION_LOCK` must not be held across git clone and setup. Keep `DETECTION_LOCK` only where the delete action's re-assessment needs it.
- In pr_info/steps/step_5.md (around line 41), make the footer tooltip report a rate-limited run as rate-limited, e.g. from `snapshot.paused_until`, instead of "ok" when `last_error` is None.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
