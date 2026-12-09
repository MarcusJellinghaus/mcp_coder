# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

pr_info/steps/step_1.md:21 — medium — The update list leaves out `tests/workflows/vscodeclaude/test_status_display.py`. `test_check_folder_dirty_clean` patches only `is_git_repository` and `get_working_tree_status`. The new wrapper would then run the real `git_status` on a `tmp_path` that is not a git repo, get `"Error"`, and `check_folder_dirty` would return True, so the test fails. Add the file and have the step patch `status.git_status` (and `git_branch`) there.
pr_info/steps/step_4.md:53 — medium — `retrying — see tooltip` drops the sessions fact error (today's `sessions error: <err>`) from the row. The planned reason `sessions unknown` (line 87) does not carry it, and §2 of the issue requires "error in tooltip and log view". Add `fact.error` as a why-line or put it in the attention reason.
pr_info/steps/step_4.md:6 — medium — Step 4 is too big for one TDD commit. It adds `would_delete` in vscodeclaude, rewrites the whole Next Action chain, moves the contributor to order 330, trims `awaiting_blocker`, and updates 7 test files. Move `would_delete` and its `test_assessment_layers.py` cases into step 3, or into a step of their own, so step 4 only changes the hub texts.
pr_info/steps/step_5.md:48 — low — The success result has no `refresh={ISSUE_CACHE: False}`. `LAUNCH_PREVIEW` and the status rows stay stale until the next issue_cache run, so a just-assigned row shows `your turn: <step>` and not the create texts (`— session starts` / `queued: …`). #1663 expects this refresh pattern from #1661's assignment module.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (update list near line 21), add tests/workflows/vscodeclaude/test_status_display.py and instruct the step to patch `status.git_status` (and `status.git_branch`) in `test_check_folder_dirty_clean` so the new wrapper does not run real git on a non-repo tmp_path.
- In pr_info/steps/step_4.md (around lines 53 and 87), keep the sessions fact error visible: add `fact.error` as a why-line in the tooltip (or include it in the `sessions unknown` attention reason) so the row/tooltip/log still carry the error required by issue §2.
- Split pr_info/steps/step_4.md: move the `would_delete` addition in vscodeclaude and its `test_assessment_layers.py` cases into step 3 or a new step of their own (renumber later steps and update pr_info/TASK_TRACKER.md accordingly), so step 4 only changes the hub Next Action texts.
- In pr_info/steps/step_5.md (around line 48), make the successful assignment result include `refresh={ISSUE_CACHE: False}` so LAUNCH_PREVIEW and status rows update right after assigning, and add a test asserting the refresh is requested.

**Changes**:

applied
applied
applied
applied: would_delete and its test_assessment_layers.py cases moved into step 3, so no renumbering was needed. TASK_TRACKER.md has no task entries yet (they are filled in automatically), so it was not changed. summary.md step list and test-file list updated.
applied

## Round 2 — 2026-12-09

**Findings**:

pr_info/steps/step_6.md:10 — medium — `tests/hub/core/columns/test_filter_values.py:61` asserts the exact set of filterable columns (`{"repo", "status", "pr", "jenkins", "session"}`). The new `assigned_to` column has `filter_values`, so this test breaks. Step 6 does not list the file, so the step's targeted test run misses the failure. Add the file and extend the expected set.
pr_info/steps/step_4.md:51 — low — The new `bot_pickup` why-line `Launch bot is off for this repo` duplicates `LAUNCH_BOT_OFF`, which `jenkins_mismatch.py:141-144` already appends for waiting rows. The tooltip then shows two "bot off" lines. Reuse `LAUNCH_BOT_OFF`, or add the line only when the mismatch contributor did not.
pr_info/steps/step_4.md:48 — low — The why-line `re-analysis once it closes` is added to every held `status-01b` row, including rows held only by an ignore label (`on hold: label wait`), where "once it closes" makes no sense. Add it only when `_hold_text` found blocker refs or a `BlockerHold`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 10), add tests/hub/core/columns/test_filter_values.py to the step's file and test list, and instruct the step to add "assigned_to" to the expected set of filterable columns asserted at line 61.
- In pr_info/steps/step_4.md (around line 51), drop the separate `Launch bot is off for this repo` why-line for `bot_pickup` and reuse `LAUNCH_BOT_OFF`, or add it only when the jenkins_mismatch contributor did not already add it, so the tooltip shows a single bot-off line. Plan a test that asserts the tooltip has exactly one bot-off line.
- In pr_info/steps/step_4.md (around line 48), add the `re-analysis once it closes` why-line only when `_hold_text` found blocker refs or a `BlockerHold`, not for rows held only by an ignore label. Plan a test for the label-only hold case.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-09

**Findings**:

pr_info/steps/step_4.md:9 — medium — The step says to delete `_ref_text` from `awaiting_blocker.py`, but `_released` still calls `_ref_text(key, own_repo)`, and the step keeps `_released` (step_4.md:65). Following the step as written breaks the kept why-line. Keep `_ref_text`, or switch `_released` to `hold.short_ref`.

**Decisions**:

dismiss

**Changes**:

dismiss
