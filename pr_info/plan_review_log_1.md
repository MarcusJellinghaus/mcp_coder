# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

pr_info/steps/step_2.md:68 — medium — The plan only says to build a `JenkinsPart` while grouping builds by issue. It never says that a key with only a queue item (dispatched, no build yet) also gets `JenkinsPart(newest=None, finished_by_step={}, queued={step})`. Without that part, step 8 reads `queued_steps` as empty, so a `bot_busy` row whose build waits in the queue for more than 3 min fires a false M1. Add a step-2 test for a key that is only in the queue.
pr_info/steps/step_3.md:43 — medium — The baseline covers only the first poll. When a job path enters the polled set later (a repo's `show` is toggled on, or `executor_job_path` is added to config.toml), up to 50 of that path's already-finished builds count as transitions. That means up to 50 log downloads inside one poll, spurious `FINISHED_BUILDS` entries and `build_refresh` re-reads, which breaks the "no baseline log downloads" rule. Make the baseline per job path (builds of a path absent from the previous poll are baseline only). Note also that the "shown repos" path filter (step_2.md:66) is not in the issue.
pr_info/steps/step_3.md:59 — medium — `pending_update` only clears a pending label whose build key equals the key's newest `FinishedBuild`, and only while that entry is still in `_finished` (2 h). An overlay from an older build stays forever in two cases: a newer build of the same issue finishes before an issue read arrives (e.g. during a rate-limit pause), or Jenkins is unreachable for longer than `KEEP_FINISHED`. The row then shows a wrong status until the hub restarts. Apply the read-time clear to any `pending_label` that has a `build_end`, and drop the "pending label of another build is left alone" test (step_3.md:79).
pr_info/steps/step_11.md:5 — medium — From steps 6, 7 and 10, the hub gets a new column, row action and footer segments. No step runs the existing `hub_ui_integration` suite: step 11 runs only its own new file. Tests such as `tests/hub/ui/test_main_window.py` (header menu and column count) and `tests/hub/ui/test_scale.py` (`footer.SEGMENTS`) can break unnoticed. Run the full `markers=["hub_ui_integration"]` set in step 11.
pr_info/steps/step_6.md:12 — low — The WHERE list leaves out two existing registry tests this step breaks: `tests/hub/core/columns/test_basic.py::test_registry_lists_columns_by_order` (column ids) and `tests/hub/core/assess/test_next_action.py::test_contributor_spec` (contributor names and orders).
pr_info/steps/step_8.md:11 — low — The WHERE list leaves out `tests/hub/core/assess/test_next_action.py::test_contributor_spec`, which asserts the exact contributor list and must gain `("jenkins_mismatch", 200)`.
pr_info/steps/step_10.md:11 — low — The WHERE list leaves out `tests/hub/core/footer/test_basic.py:127`, which asserts `SEGMENTS == [LAST_FETCH, ENGINE_STATE, RATE_LIMIT_SEGMENT]` and fails once the two segments are added.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 68), state that a key that has only a queue item (dispatched, no build yet) also gets `JenkinsPart(newest=None, finished_by_step={}, queued={step})`, so step 8 sees its `queued_steps`. Add a step-2 test for a key that exists only in the queue.
- In pr_info/steps/step_3.md (around line 43), make the baseline per job path: when a job path was not polled in the previous poll, its builds are baseline only. They are not transitions, so they trigger no log downloads, no `FINISHED_BUILDS` entries and no `build_refresh`. Add a test where a job path joins the polled set after the first poll.
- In pr_info/steps/step_3.md (around line 59), change the `pending_update` read-time clear so it drops any `pending_label` that has a `build_end`, not only one whose build key matches the newest `FinishedBuild` still in `_finished`. Remove the test 'pending label of another build is left alone' (step_3.md:79) and add a test where an older build's overlay is cleared after a newer build has finished or the build has aged out of `_finished`.
- In pr_info/steps/step_11.md, run the full `markers=["hub_ui_integration"]` suite in addition to the new test file, so regressions in `tests/hub/ui/test_main_window.py` and `tests/hub/ui/test_scale.py` are caught.
- Add the existing tests that will break to the WHERE lists: in step_6.md, `tests/hub/core/columns/test_basic.py::test_registry_lists_columns_by_order` and `tests/hub/core/assess/test_next_action.py::test_contributor_spec`; in step_8.md, `tests/hub/core/assess/test_next_action.py::test_contributor_spec` (add `("jenkins_mismatch", 200)`); in step_10.md, `tests/hub/core/footer/test_basic.py` (the `SEGMENTS` assertion around line 127), updated to include the two new footer segments.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

pr_info/steps/step_2.md:64 — low — The not-configured early return skips two things. It leaves `self._previous` / `self._previous_paths` unreset, and it emits none of step 3's overlay-clear memory functions. If credentials go away and then come back, every build that finished in between counts as a transition: up to 50 log downloads per path, plus `FINISHED_BUILDS` entries. Any `pending_label` set before the credentials went away also stays on the row. Reset the baseline on this path (`_previous = None`) and still emit the clear functions for `_overlays`.
pr_info/steps/step_8.md:58 — low — `running` comes only from `part.newest`, and only when its status is `"running"`. Say a newer build of another step for the same issue has already finished while an older build is still running. The running build is then invisible: a false M1 can fire for a busy label whose build is still running, or M2 is missed. Derive `running` from the issue's running build in the poll, not from `newest`. One option is a `running: BuildInfo | None` field on `JenkinsPart`, set in step 2.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 64), change the not-configured early return so it resets the transition baseline (`_previous = None` and `_previous_paths` cleared). Then, when credentials come back, the first poll is baseline only: no log downloads and no `FINISHED_BUILDS` entries. Still emit step 3's overlay-clear memory functions for `_overlays` on that path, so pending labels do not stay on rows. Add a test that removes the credentials and then restores them.

**Changes**:

applied
applied

## Round 3 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
