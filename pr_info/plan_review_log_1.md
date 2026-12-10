# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_3.md:43 — medium — `LAUNCH_LOGGERS` is defined a second time in `hub/core/log_handlers.py`, but `hub/ui/log_view.py:66` already has `LAUNCH_LOGGERS = frozenset({"mcp_coder.hub.launch", "mcp_coder.hub.bot"})`. Keep one definition in core (built from `launch_bot.LOGGER_NAME` and `launch_log.LOGGER_NAME`) and have `log_view` import it, so the launch log and the log view's launch filter can't drift apart.
pr_info/steps/summary.md:26 — medium — With per-repo `bot` defaulting to on, Settings → Repos… shows the Bot checkbox ticked but disabled (`disabled=bot_config_error`) for repos that the new rule quietly leaves out (no `executor_job_path`). A repo with a broken executor section is worse: it shows ticked and disabled, cannot be excluded, and keeps `N repos skipped (config)` in the footer. This conflicts with the issue's "Settings → Repos… stays the way to exclude a repo". Either show the checkbox as off/unavailable for repos outside the bot set, or state the intended behaviour explicitly and add a test for it.
pr_info/steps/summary.md:25 — low — This departs from the issue's Constraints, which say `NOT_STARTED_REASON` and the bot footer tooltips should point to `hub-launch.log`; the plan keeps `NOT_STARTED_REASON` and the "Failed: …" tooltip on `hub.log`. The rationale is reasonable, but it should be confirmed against the issue or noted as a decision in the issue.
pr_info/steps/step_1.md:41 — low — Seeding `{settings_version: 2}` for a missing file puts the marker into every first save. Existing exact-content assertions will then fail, e.g. `tests/hub/core/test_settings.py:106` and `:155` (`== {"view_mode": "all"}`). Also, UI tests that build the app without `EngineFactory` (`tests/hub/ui/test_app.py`, `test_log_view.py`, `test_tray.py`) will now go through the migration. The step's WHERE and test list cover only `conftest.py`, so it should name these files too.
pr_info/steps/step_4.md:61 — low — While `config.toml` is unreadable (`config_error` set, empty registry) and a launch toggle is on, `launch_repos` gives `()`. The footer then shows yellow `no repo enabled`, plus a WARNING telling the user to tick repos in Settings → Repos…, which hides the real cause. Skip the key (or the line) when `config_error` is set.

**Decisions**:

tasks

- pr_info/steps/step_3.md:43 — drop the second `LAUNCH_LOGGERS` definition. Keep a single `LAUNCH_LOGGERS` in `hub/core/log_handlers.py`, built from `launch_bot.LOGGER_NAME` and `launch_log.LOGGER_NAME`. Change `hub/ui/log_view.py:66` to import it instead of defining its own frozenset. Add this change to the step's WHERE and test list.
- pr_info/steps/summary.md:26 (and the step that touches Settings → Repos…) — say what the Bot checkbox does for repos outside the bot set: repos with no `executor_job_path` and repos whose executor config is broken. Show it unticked and disabled, not ticked and disabled. Make sure a repo with a broken executor section does not add to `N repos skipped (config)` while it stays excluded. Add a test for both cases so Settings → Repos… stays the way to exclude a repo.
- pr_info/steps/step_1.md:41 — add the tests broken by seeding `{settings_version: 2}` to the WHERE and test list: the exact-content assertions in `tests/hub/core/test_settings.py` (~lines 106 and 155) and the UI tests that build the app without `EngineFactory` (`tests/hub/ui/test_app.py`, `tests/hub/ui/test_log_view.py`, `tests/hub/ui/test_tray.py`). Say how each is updated.
- pr_info/steps/step_4.md:61 — when `config_error` is set, leave out the `no repo enabled` footer key/line and its WARNING that sends the user to Settings → Repos…, so the config error stays the visible cause. Add a test for this case.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`pr_info/steps/summary.md:17` — high — The plan contradicts the issue on repos whose executor section is broken. The issue says a repo that has an executor section but fails `validate_repo_config` counts as "skipped (config)". In the plan, such a repo with default settings is left out quietly with one INFO line. It is also inconsistent inside the plan: `cycle_repos` only checks `executor_job_path`, so this repo stays in `launch_repos` and in the toolbar tooltip ("Launch bot: a, bad"). Settings → Repos… shows it unticked, and the cycle never dispatches it or counts it. Next to a working repo, a typo in the executor config then produces no signal at all. Fix: only a repo with no `executor_job_path` gets an unticked, disabled Bot checkbox. A broken executor section shows ticked and enabled, counts as skipped (config) with a WARNING, and unticking it saves `false`.
`pr_info/steps/step_2.md:72` — high — Same cause in the Bot checkbox rule: "error, not explicit → unticked, disabled" also applies to broken executor sections, not only to a missing `executor_job_path`. Split `bot_config_error` into "no job path" and "invalid section" in the rule and in the parametrized tests (lines 87-88).
`pr_info/steps/step_6.md:42` — high — Same cause in `_usable_repos`: "counted only when `bot: true` is saved" turns the issue's counted case (executor section present but invalid) into a quiet INFO. The test at line 78 ("broken executor section … default settings → `summary.skipped == ()`, no WARNING") locks in the wrong behaviour.
`pr_info/steps/step_7.md:57` — medium — The waiting rule tracks every open covered issue with a `WORKFLOW_MAPPING` label. That includes issues the coordinator skips on purpose: an open native blocker at a label that is not a promotion target, and issues with an ignore label (`ignore_reason` in `workflow_utils.issue_helpers`). Such an issue gives a permanent yellow warning and a false WARNING whenever the executors are idle. Leave out issues whose `ignore_reason(...)` is not None, and add a test for a blocked issue that waits more than 10 min.

**Decisions**:

tasks

- Fix broken-executor repos in pr_info/steps/summary.md:17, step_2.md:72 (tests at 87-88) and step_6.md:42 (test at 78) so the plan matches the issue: a repo with an executor section that fails `validate_repo_config` counts as 'skipped (config)'. This replaces the round-1 rule that left these repos out quietly. (a) Split `bot_config_error` into 'no executor_job_path' and 'invalid executor section'. Only 'no executor_job_path' gets an unticked, disabled Bot checkbox and is left out quietly. An invalid section shows ticked and enabled under default settings, and unticking it saves `bot: false`. (b) In `_usable_repos`, count a repo with an invalid executor section and default (not explicitly false) settings in `summary.skipped` and log a WARNING. Replace the step_6 test at line 78 with this expected behaviour. (c) Keep `cycle_repos`/`launch_repos` and the toolbar tooltip consistent with this rule, and split the step_2 parametrized tests into both cases.
- pr_info/steps/step_7.md:57 — leave issues where `workflow_utils.issue_helpers.ignore_reason(...)` is not None (ignore label, open native blocker at a label that is not a promotion target) out of the waiting rule, so they never cause the yellow waiting warning or its WARNING. Add a test: a blocked issue that has waited more than 10 min while the executors are idle gives no warning.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:39` — medium — The plan only covers #1723 landing second. #1723 is already being implemented, has no PR yet, and is likely to merge first. In that case step 1 would create a second load-problem record (a plain string `load_problem`) and a second engine-side notice, next to the record #1723 adds (kind / file / error / `.bak` time) and its own notice that `HubEngine.start()` logs. Step 1 also keeps `_load`'s WARNING, which #1723 lowers to DEBUG, and doesn't say that "readable without marker" must cover data loaded from `.bak`. Add one sentence: if #1723 has merged, extend its record (add the migrated repos, log it on `mcp_coder.hub.launch`) instead of creating `load_problem`.

**Decisions**:

dismiss

**Changes**:

dismiss
