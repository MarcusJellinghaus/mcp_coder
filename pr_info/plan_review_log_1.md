# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_7.md:13 — high — Step 7 updates only `test_readonly_shown_and_unknown_kind_skipped`. `tests/hub/ui/test_repo_dialog.py:125` (`test_settings_menu_opens_the_repo_dialog`) also uses the real `REPO_SETTINGS` and asserts the widget list is exactly `show/interactive/bot/auto_merge`. Once step 7 registers the `link`/`button`/`text`/`chores` factories, that test will fail. The step needs to update it, or the step's commit will not be green.
pr_info/steps/step_7.md:56 — medium — Existing dialog tests patch only `settings_ui.get_config_values`: `_no_config_toml` in `test_repo_dialog.py` and the patch in `test_interactive_launch_ui.py`, plus `test_launch_bot_ui.py`, which patches no config read. After step 7, the dialog calls the new `verify_repo_disabled` and `open_repo_session_disabled` callbacks, which read config through `repo_extras.get_config_values`. They would read the real config.toml from those tests, so the tests no longer run in isolation. The step should say how the existing tests patch `repo_extras` as well.
pr_info/steps/step_7.md:38 — medium — `_text` compares the edited text with `engine.settings.get(key)`, which is `None` when no label is saved. The field shows the default `"chores"`, so an `editingFinished` without any edit still writes `"chores"` to `hub.json` and fires the change callback. That contradicts the "unchanged text → no write" test at line 60. Compare against the displayed value instead (`str(value)`, or `get(key, DEFAULT_CHORE_LABEL)`).
pr_info/steps/step_5.md:45 — low — `resolve_repo_folder` reads and checks `workspace_base` again through `get_config_values`. The existing `load_vscodeclaude_config()` already raises `ValueError` with a message for the same cases, and F1's `open_session` uses it. Reuse it and turn the `ValueError` into the reason string (DRY/KISS).
pr_info/steps/step_5.md:78 — low — The "one action per repo at a time" acceptance criterion is only checked through `scope == "repo"`. The issue says busy and non-blocking tests use events or futures. Add one test with an event-blocked `verify_repo`, where a second `open_repo_session` for the same repo is rejected as "repo is busy" while a different repo is accepted.
pr_info/steps/summary.md:18 — low — The plan drops the `workspace.py` split, which the issue lists both as Plan step 2 and in its Decisions table ("split first"). The issue's reason for the split (no code added to `workspace.py` first) still holds, because the plan only changes one annotation there. But the deviation from the issue's decision should be stated for the issue owner to confirm. The step 8 docs could note it, or the issue could be updated.

**Decisions**:

tasks

- In pr_info/steps/step_7.md, add an update to `test_settings_menu_opens_the_repo_dialog` (tests/hub/ui/test_repo_dialog.py:125). That test asserts the exact widget list `show/interactive/bot/auto_merge` from the real `REPO_SETTINGS`. Once the `link`/`button`/`text`/`chores` factories are registered, its expected list must include the new entries so the step's commit stays green.
- In pr_info/steps/step_7.md, state how existing dialog tests isolate the new config reads. `_no_config_toml` in test_repo_dialog.py, the patch in test_interactive_launch_ui.py, and test_launch_bot_ui.py, which patches nothing today, must also patch `repo_extras.get_config_values`, or stub the `verify_repo_disabled`/`open_repo_session_disabled` callbacks. Otherwise they read the real config.toml.
- In pr_info/steps/step_7.md, fix the `_text` factory. It must compare the edited text against the displayed value (`engine.settings.get(key, DEFAULT_CHORE_LABEL)` / `str(value)`), not `engine.settings.get(key)`. An `editingFinished` without an edit must then write nothing to hub.json and must not fire the change callback, as the 'unchanged text → no write' test requires.
- In pr_info/steps/step_5.md, have `resolve_repo_folder` reuse `load_vscodeclaude_config()` instead of reading and checking `workspace_base` again through `get_config_values`. Catch its `ValueError` and return the message as the reason string. Adjust the step's tests to match.
- In pr_info/steps/step_5.md, add a test for one action per repo at a time. Block `verify_repo` on an event, then check that a second `open_repo_session` for the same repo is rejected as 'repo is busy' while an action on a different repo is accepted. Release the event at the end.
- In pr_info/steps/summary.md, add a short note that the plan departs from the issue's decision to split `workspace.py` first (Plan step 2 / Decisions table), with the reason: only one annotation changes in `workspace.py`. Flag the note for the issue owner to confirm.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

pr_info/steps/step_5.md:78 — low — The busy-slot test doesn't say to create `<workspace_base>/a_repo` on disk. Without that folder, `_verify_run` returns "Open session first" before it reaches the event-blocked `execute_command`, so the repo slot is never held and the "repo is busy" assertion fails. State that the test creates the standard folder in `tmp_path` and that the patched `load_vscodeclaude_config` points `workspace_base` at it.
pr_info/steps/step_7.md:43 — low — The generic `text` widget factory compares against `DEFAULT_CHORE_LABEL`, which ties every future `text` setting to the chores default. Compare against the value shown in the field instead: keep `str(value)` in a local and update it after each write. The "no write without an edit" behaviour stays the same.

**Decisions**:

tasks

- In pr_info/steps/step_5.md, change the busy-slot test so it creates the standard repo folder `<workspace_base>/a_repo` under `tmp_path`, and the patched `load_vscodeclaude_config` returns that `tmp_path` as `workspace_base`. This way `_verify_run` reaches the event-blocked `execute_command` and holds the repo slot, instead of returning 'Open session first' early.
- In pr_info/steps/step_7.md, make the `text` widget factory compare edits against the value shown in the field, not `DEFAULT_CHORE_LABEL`. Store `str(value)` in a local when the widget is built and update it after each successful write. An `editingFinished` without an edit must still not write.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

pr_info/steps/step_2.md:45 — high — The step says to reuse the patching style of `test_session_setup_flow.py`. That file's `_FakeRun` does `import subprocess` and returns `subprocess.CompletedProcess`. In `.importlinter`, the `subprocess_isolation` contract exempts only `tests.workflows.vscodeclaude.test_session_setup_flow`. So the new `tests/workflows/vscodeclaude/test_session_setup_no_issue.py` would break lint-imports. Step 2's checks are only pylint, mypy and pytest, so nothing catches this until CI. Fix: add the orchestrate, banner and settings-scan tests to `test_session_setup_flow.py`, which has room under 750 lines. Alternatively, say the new file must not import `subprocess` (use a `MagicMock` with `returncode`) and add lint-imports to the step's checks.

**Decisions**:

tasks

- In pr_info/steps/step_2.md, put the orchestrate, banner and settings-scan tests in the existing `tests/workflows/vscodeclaude/test_session_setup_flow.py` instead of a new `test_session_setup_no_issue.py`. That file is the only one the `subprocess_isolation` contract exempts. Also add `mcp__mcp-tools-py__run_lint_imports_check` to the step's checks.

**Changes**:

push-failed

**Escalate reason**: push-failed
