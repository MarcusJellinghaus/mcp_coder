# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_4.md:34` — medium — The test-migration list leaves out `tests/test_formatter_mocks_fixture.py`. Its tests `test_implement_core_is_patched` and `test_real_formatters_marker_opts_out` read `vars(implement_core)["run_formatters"]`. Once `core.py` stops importing `run_formatters`, that lookup raises KeyError, so the step's "all tests pass" gate fails. Add the file to the list and point it at `mcp_coder.workflows.implement.steps`.
`pr_info/steps/step_4.md:19` — medium — Step 4 is too big for one commit and one LLM context. It rewrites `core.py`, deletes `failure_reporting.py`, rewrites `test_failure_reporting.py` into workflow tests, and moves about 550 `implement.core` references across 14 test files. It also does the `.importlinter` contract, both docs, `vulture_whitelist.py`, the `handoff.py` comment and the `TrackerPrepError` docstring. Those last items are not needed for the switch to work, so move them to a separate step 5.
`pr_info/steps/step_3.md:168` — low — `count_tracker_tasks` lives in `task_tracker_prep.py`, but its tests are planned in `test_steps.py`. Since tests mirror source files, put them in `tests/workflows/implement/test_task_tracker_prep.py` and test only `log_start_progress` in `test_steps.py`.
`pr_info/steps/step_4.md:28` — low — The `workflows.md` edits miss the "Rule of two" paragraph (`docs/architecture/workflows.md:81`). It still says `implement` takes over `require_formatter_config` "when converted". Update it to name `implement` as a current user, next to `create_plan`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (test-migration list near line 34), add tests/test_formatter_mocks_fixture.py: its tests test_implement_core_is_patched and test_real_formatters_marker_opts_out read vars(implement_core)["run_formatters"], so point them at mcp_coder.workflows.implement.steps. Otherwise they raise KeyError once core.py stops importing run_formatters.
- Split pr_info/steps/step_4.md. Keep the core switch in step 4: the core.py rewrite, deleting failure_reporting.py, rewriting test_failure_reporting.py and migrating the implement.core test references. Move the follow-up items to a new pr_info/steps/step_5.md: the .importlinter contract, both docs edits, vulture_whitelist.py, the handoff.py comment and the TrackerPrepError docstring. Give step 5 its own quality-check gate, and update any step index or summary in pr_info/steps that lists the steps.
- In pr_info/steps/step_3.md (around line 168), plan the count_tracker_tasks tests in tests/workflows/implement/test_task_tracker_prep.py, which mirrors task_tracker_prep.py. Keep only the log_start_progress tests in test_steps.py.
- In the workflows.md edits of the step that owns the docs changes, add an update to the 'Rule of two' paragraph (docs/architecture/workflows.md:81). It should name implement as a current user of require_formatter_config next to create_plan, instead of saying implement takes it over 'when converted'.

**Changes**:

applied
applied
applied
applied
applied
