# review-plan review log 2

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_7.md:17 — low — The step says the new patches mean "no test reads the real config.toml", but `tests/hub/ui/test_launch_bot_ui.py` never patches `settings_ui.get_config_values`. After step 7, the dialog in that test builds the link and chores widgets, and their value callbacks (`_github_value`, `_chores_value`) read the real config.toml through it. The callbacks catch errors, so no assertion fails, but the test still reads the developer's real config. Fix: in that file's autouse fixture, patch `settings_ui.get_config_values` as well as the `repo_extras` reads.

**Decisions**:

tasks

- In pr_info/steps/step_7.md, extend the test-isolation instructions to include tests/hub/ui/test_launch_bot_ui.py: in that file's autouse fixture, patch settings_ui.get_config_values in addition to the repo_extras reads, so the link and chores widget callbacks (_github_value, _chores_value) never read the developer's real config.toml. Keep the step's claim that no test reads the real config.toml, which holds once this patch is added.

**Changes**:

applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
