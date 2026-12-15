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

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_2.md:27` — medium — The step 2 test list leaves out `tests/workflows/implement/test_core_auth.py`. Its line 67 patches `failure_reporting.get_diff_stat` through the `_REPORTING` alias, which is why a search for the literal target misses it. Step 2 moves `comment_parts` to `definition.py`, so `failure_reporting` no longer imports `get_diff_stat` (ruff F401 removes it). That patch then raises AttributeError and breaks step 2's "all existing implement tests pass" gate. Add `test_core_auth.py` to step 2's modified tests and point the patch at `definition.get_diff_stat`.
`pr_info/steps/step_3.md:180` — low — The `check_ci` tests in `test_steps.py` don't patch `steps.get_latest_commit_sha`. In step 3 the autouse `_stub_head_sha` in `tests/workflows/implement/conftest.py` still stubs only `core.get_latest_commit_sha`, so `expected_sha=get_latest_commit_sha(p)` reads real git. The issue says to move that patch together with the CI step. In step 3, have the conftest fixture stub both `core.` and `steps.get_latest_commit_sha`; step 4 then drops the `core.` stub.
`pr_info/steps/step_5.md:18` — low — The `workflows.md` edits miss line 7: "`create_plan` is the first workflow built this way; the others still report their own failures". After step 4 that is false for `implement`. Update it to name `implement` as converted too.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (modified-tests list near line 27), add tests/workflows/implement/test_core_auth.py. Its patch at line 67 goes through the _REPORTING alias to failure_reporting.get_diff_stat; point it at definition.get_diff_stat, because step 2 moves comment_parts to definition.py and failure_reporting no longer imports get_diff_stat.
- In pr_info/steps/step_3.md (around line 180), have the autouse _stub_head_sha fixture in tests/workflows/implement/conftest.py stub both core.get_latest_commit_sha and steps.get_latest_commit_sha, so the check_ci tests in test_steps.py do not read real git. In pr_info/steps/step_4.md, add dropping the core. stub from that fixture once core.py no longer imports get_latest_commit_sha.
- In pr_info/steps/step_5.md (workflows.md edits near line 18), also update docs/architecture/workflows.md line 7. It should name implement next to create_plan as a workflow built this way, instead of saying the others still report their own failures.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
