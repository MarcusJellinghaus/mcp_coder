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

## Round 2 — 2026-12-07

**Findings**:

pr_info/steps/step_3.md:117 — medium — `_delivered` waits until every enabled repo has `last_fetched`. If `issue_cache` never succeeds for one enabled repo (permission error, 404), cleanup, restart and launch stop for all repos, with no message anywhere. Fix: pass only the delivered repos as `enabled_repos`; G2 then leaves the undelivered repo's sessions alone. Line 144 also claims the not-delivered branch "only happens before the first delivery", but it also happens when a newly shown repo has not been fetched yet. In that case the empty `CycleResult()` wipes `LAUNCH_OUTCOMES` and `LAUNCH_CAPACITY`, so that branch should return `_carry_over(ctx)` instead.
pr_info/steps/step_3.md:151 — low — `ctx.stop` is checked only after the locks are taken. When an `open_session` holds `SESSIONS_LOCK` during git clone and setup, quitting the hub blocks until that launch ends, because `CycleRunner.stop_all()` joins cycles without a timeout before the action pools get their bounded join. That defeats "long_running joined only up to `stop_timeout`". Fix: acquire `SESSIONS_LOCK` in a timeout loop that checks `ctx.stop`.
pr_info/steps/step_5.md:41 — low — The tooltip's "rate-limited" comes from the global `snapshot.paused_until`, and `CycleState.paused_until` holds the same global value. A pause started by `issue_cache` therefore labels a cycle run that succeeded as rate-limited.
pr_info/steps/step_8.md:79 — low — A manual launch from `open_session` (and an intervention) writes no `mcp_coder.hub.launch` line. The plan counts R-83 as covered, and R-83 says "each launch logs one line". The action already collects `outcomes`, so it can log them with `launch_log.format_outcome`.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 117), stop `_delivered` from waiting until every enabled repo has `last_fetched`. Pass only the repos that have been delivered as `enabled_repos`, so a repo whose `issue_cache` keeps failing does not block cleanup, restart and launch for the other repos. G2 must leave the undelivered repo's sessions alone. Around line 144, fix the claim that the not-delivered branch only happens before the first delivery: it also happens when a newly shown repo has not been fetched yet. Make that branch return `_carry_over(ctx)` instead of an empty `CycleResult()`, so `LAUNCH_OUTCOMES` and `LAUNCH_CAPACITY` are kept.
- In pr_info/steps/step_3.md (around line 151), acquire `SESSIONS_LOCK` in a loop that waits with a timeout and checks `ctx.stop` on each pass. Without this, quitting the hub blocks until an `open_session` launch that holds the lock finishes its git clone and setup, because `CycleRunner.stop_all()` joins cycles without a timeout.
- In pr_info/steps/step_8.md (around line 79), make `open_session` (and the intervention path) write one `mcp_coder.hub.launch` log line per launch. Format the collected `outcomes` with `launch_log.format_outcome`, so R-83 is actually covered.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
