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
