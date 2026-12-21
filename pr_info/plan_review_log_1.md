# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

pr_info/steps/step_4.md:55 — low — The "Fixing N regression(s) in <request> (attempt a/2)..." line has no log level. It must be OUTPUT, as in today's `_fix_turn`, because step 5 makes `fix_conflict/test_output_lines.py` assert this line among the output lines.
pr_info/steps/step_5.md:148 — low — `test_engine_branch_moved.py::test_foreign_commit_fetched_just_before_the_push` does the foreign push on check call 2 (`all_checks.call_count == 2`). After the change a clean run makes one call per request, so with the one-request binding there is no call 2 and the test breaks. The step only says "update call counts"; it should say to do the foreign push on the first, post-rebase call.
pr_info/steps/step_6.md:9 — low — The test drives `run_llm_rebase`, not `check_loop`, so the name `test_check_loop_real_git.py` breaks the "tests mirror source / map each test to the module it calls" rule. `test_engine_branch_moved.py` already has nearly the same real-git fixture (`all_checks`), so these two cases belong there, reusing that fixture after it is switched to `_run_check`/`get_binding`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md around line 55, state that the "Fixing N regression(s) in <request> (attempt a/2)..." line is logged at OUTPUT level, as in today's `_fix_turn`, so that step 5's assertion in `fix_conflict/test_output_lines.py` holds.
- In pr_info/steps/step_5.md around line 148, change the instruction for `test_engine_branch_moved.py::test_foreign_commit_fetched_just_before_the_push`: it should do the foreign push on the first (post-rebase) check call, not on `all_checks.call_count == 2`. After the change a clean run makes only one check call per request, so there is no second call.
- In pr_info/steps/step_6.md around line 9, drop the new `test_check_loop_real_git.py` file. Put the two real-git cases in `test_engine_branch_moved.py` instead, reusing its existing `all_checks` real-git fixture after that fixture is switched to `_run_check`/`get_binding`, so the tests stay mapped to the module they call (`run_llm_rebase`).

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-21

**Findings**:

pr_info/steps/step_5.md:5 — medium — Step 5 is too big for one commit. It wires the loop into the engine, changes the `_marker_filter_text` signature, deletes `_run_all_checks`/`FixTexts`, rewrites the `patched` fixture, and edits about 10 test files. Removing `_run_all_checks`/`FixTexts` and porting `test_checks.py`/`test_command_toolkit_binding.py` do not depend on the wiring. Move them into their own step after step 5 so step 5 fits in one LLM context and one TDD commit.

**Decisions**:

tasks

- Split pr_info/steps/step_5.md into two steps. Keep in step 5: wiring the loop into the engine, the `_marker_filter_text` signature change, the `patched` fixture rewrite, and the engine test updates that depend on these. Create a new step right after step 5 for deleting `_run_all_checks`/`FixTexts` and porting `test_checks.py` and `test_command_toolkit_binding.py`. Renumber the later step files and update any cross-references between steps (e.g. step 6's mention of the `all_checks` fixture switch) to match.

**Changes**:

applied
applied

## Round 3 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
