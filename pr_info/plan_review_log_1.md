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
