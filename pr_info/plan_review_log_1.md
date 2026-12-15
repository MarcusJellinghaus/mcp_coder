# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_2.md:92` — medium — The patch-target rule only redirects "private or shim" names to `git_only`. Step 1 adds patches of `mcp_coder.workflow_steps.rebase.attempt_rebase_and_push` in the create_pr and merge tests (`step_1.md:105`). After step 2 that string points at the package's re-export, not the `git_only` global that `rebase_and_push_or_reset` calls. The patch would still resolve but replace nothing. State that every patch of `mcp_coder.workflow_steps.rebase.<name>`, public names included, is retargeted to `…rebase.git_only.<name>`, and list those create_pr and merge tests.
`pr_info/steps/step_3.md:22` — medium — The test list leaves out `tests/workflow_utils/test_phase_lines_shared.py`. Its `test_llm_crash_logs_one_ok_pair` patches `{_REBASE_AUTO}.run_rebase_workflow` (`fallback.run_rebase_workflow` after step 2), so the rename to `run_llm_rebase` makes that `patch()` raise `AttributeError`. Add the file to WHERE and Tests.
`pr_info/steps/step_2.md:14` — medium — In one commit, step 2 moves 9 source modules and 22 test files, adds `tests/rebase_fixtures.py`, and retargets about 122 patch references plus 17 caplog sites. That is too much to review or implement in one pass (refactoring principles: small steps, short compact diff). Split it into 2a and 2b. 2a: `workflow_steps/rebase.py` → `rebase/git_only.py` + `__init__.py`, plus its 7 test files. 2b: the eight `workflows/rebase*.py` modules, `tests/workflows/rebase/` and the fixtures module. Both in-between states are solid; in 2a, `workflows/rebase.py` temporarily imports its two private names from `.git_only`.
`pr_info/steps/step_3.md:134` — low — The engine tests in `tests/workflow_steps/rebase/` would import `exit_code` from `mcp_coder.cli.commands.rebase`, so step-layer tests depend on the script layer whose mapping this issue confines to the CLI. Assert `reason` / `needs_human` directly, as the CLI's own `exit_code` table test already covers the mapping.
`pr_info/steps/step_3.md:39` — low — Only the `llm_stats` docstring is updated. The `RebaseOutcome.ok` docstring ("origin/<branch> holds HEAD") is wrong for the engine's no-op `ok`. The `llm_detail` docstring ("None when it did not run") is wrong now that the engine always sets it. Update both in this step.
`pr_info/steps/summary.md:128` — low — `docs/configuration/toolkits.md` and `docs/repository-setup/github.md` are listed as modified, but no step assigns them. The issue's `cli/command_catalog.py` is missing. None of the three names a moved module or exit code. Assign them to a step, or drop them and note that they were checked and need no change.
`pr_info/steps/step_2.md:68` — low — The moved tests keep their old file names, which don't match the new modules: `test_rebase*.py` → `git_only.py`, `test_rebase_automated.py` → `fallback.py`, `test_rebase_permissions.py` → `permissions.py`, `test_workflow*.py` → `engine.py`. Planning and refactoring principles say test structure mirrors source. Renaming the files during the move is an allowed edit.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 92), change the patch-target rule so that every patch of `mcp_coder.workflow_steps.rebase.<name>`, public names included (e.g. `attempt_rebase_and_push`), is retargeted to `mcp_coder.workflow_steps.rebase.git_only.<name>`. List by path the create_pr and merge test files that step 1 adds such patches to (step_1.md:105).
- In pr_info/steps/step_3.md, add `tests/workflow_utils/test_phase_lines_shared.py` to WHERE and Tests. State that the `run_rebase_workflow` patch in `test_llm_crash_logs_one_ok_pair` (`fallback.run_rebase_workflow` after step 2) is retargeted to `run_llm_rebase`.
- Split pr_info/steps/step_2.md into step 2a and step 2b, and update summary.md and the later step numbering to match. 2a: `workflow_steps/rebase.py` → `workflow_steps/rebase/git_only.py` + `__init__.py`, plus its 7 test files; `workflows/rebase.py` temporarily imports its two private names from `.git_only`. 2b: the eight `workflows/rebase*.py` modules, `tests/workflows/rebase/` and `tests/rebase_fixtures.py`. Give each sub-step its own patch-target and caplog retargeting list.
- In pr_info/steps/step_3.md (around line 134), drop the import of `exit_code` from `mcp_coder.cli.commands.rebase` in the engine tests under `tests/workflow_steps/rebase/`. Have those tests assert `reason` / `needs_human` directly, and leave the exit-code mapping to the CLI's `exit_code` table test.
- In pr_info/steps/step_3.md (around line 39), add two docstring updates next to the `llm_stats` one: `RebaseOutcome.ok` should also cover the engine's no-op `ok`, where nothing is pushed. `llm_detail` should say the engine always sets it, instead of "None when it did not run".
- In pr_info/steps/summary.md (around line 128), sort out the stray files. Either assign `docs/configuration/toolkits.md`, `docs/repository-setup/github.md` and `cli/command_catalog.py` to a step, each with the specific change, or drop them from the modified list and note that they were checked and need no change.
- In the step 2 sub-steps, rename the moved test files so they mirror the new source modules: `test_rebase*.py` → `test_git_only*.py`, `test_rebase_automated.py` → `test_fallback.py`, `test_rebase_permissions.py` → `test_permissions.py`, `test_workflow*.py` → `test_engine*.py`. List the old → new names in WHERE.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_2.md:25` — low — Step 2 renames `tests/workflow_steps/test_rebase.py` → `rebase/test_git_only.py` and `test_rebase_branch_moved.py` → `rebase/test_git_only_branch_moved.py`, but no step updates the `vulture_whitelist.py` comments that name these files (lines 321 and 337: `workflow_steps/test_rebase.py`, `workflow_steps/test_rebase_branch_moved.py`). The issue requires these comments to follow the moved test paths. Step 3 only covers the three comments for `tests/workflows/rebase/`. Add an "Other files" entry for `vulture_whitelist.py` to step 2.
`pr_info/steps/step_1.md:68` — low — Step 1 removes the `head_before` parameter of `_check_mergeability_and_ci`. It does not mention the direct test call that passes it positionally: `tests/workflows/create_pr/test_output_lines.py:364` (`TestPhaseBCiLines._run`, passing `_SHA` as the third argument). The tests in that class also patch `_POST._attempt_rebase_and_push`. List this call site under "update existing tests": drop the argument, and switch the conflict test to the helper (or to the real helper's collaborators).

**Decisions**:

tasks

- In pr_info/steps/step_2.md, add an "Other files" entry for `vulture_whitelist.py`: update the comments at lines 321 and 337 from `workflow_steps/test_rebase.py` and `workflow_steps/test_rebase_branch_moved.py` to `workflow_steps/rebase/test_git_only.py` and `workflow_steps/rebase/test_git_only_branch_moved.py`.
- In pr_info/steps/step_1.md (around line 68), under "update existing tests", list the direct call in `tests/workflows/create_pr/test_output_lines.py:364` (`TestPhaseBCiLines._run`): drop the positional `head_before` argument (`_SHA`). Also switch the conflict test in that class off `_POST._attempt_rebase_and_push`, onto the new helper or the real helper's collaborators.

**Changes**:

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
