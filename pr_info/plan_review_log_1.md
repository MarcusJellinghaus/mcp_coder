# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_1.md:99` — low — The targeted test list leaves out three test files that use the `merge.py` import this step changes: `tests/workflow_steps/test_merge.py`, `test_merge_reasons.py` and `test_merge_repo_url.py` (they patch `merge._poll_for_ci_completion`). Step 1 commits without running them; the full unit suite runs only in step 2.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 99), add tests/workflow_steps/test_merge.py, tests/workflow_steps/test_merge_reasons.py and tests/workflow_steps/test_merge_repo_url.py to step 1's targeted pytest list. These files patch merge._poll_for_ci_completion, and step 1 changes that import.

**Changes**:

applied
applied

## Round 2 — 2026-12-09

**Findings**:

`pr_info/steps/step_1.md:97` — medium — Check 1 says the search for `workflow_steps\.ci\.time|setattr\(ci, "time"` must return no matches, but it has no `glob`. It searches the whole project, so it will always match the plan files' own text (`step_1.md:7,39,50`, `summary.md:32,77`) and the check can never pass. It also misses the f-string form `patch(f"{_CI}.time.sleep")` in `test_output_lines.py` and `test_phase_lines_commit_ci.py`, which are exactly the 3 hand-edited targets of Part A item 2. Fix: limit the search to `glob="**/*.py"` and add `\{_CI\}\.time` to the pattern (same fix for the ALGORITHM search at `step_1.md:89`).
`pr_info/steps/step_1.md:99` — low — Step 1 edits `tests/ci_fix_drive.py` and moves the import `merge.py` uses, but the targeted test list leaves out the other files that depend on them: `tests/cli/commands/test_check_branch_status_auto_fixes.py` and `tests/workflows/fix_ci/test_core.py` (both import `patch_ci_fix_externals`), and `tests/workflow_steps/test_phase_lines_rebase_merge.py` (runs the real `merge` CI poll). Step 1 commits without running them; only step 2's full suite would catch a failure.

**Decisions**:

tasks

- In pr_info/steps/step_1.md:97 (Check 1), scope the search for `workflow_steps\.ci\.time|setattr\(ci, "time"` to `glob="**/*.py"` and extend the pattern with `\{_CI\}\.time`. Without the glob the search matches the plan files' own text, so the check can never pass. Without the new alternative it misses the f-string patches in test_output_lines.py and test_phase_lines_commit_ci.py. Make the same change to the ALGORITHM search at step_1.md:89.
- In pr_info/steps/step_1.md:99, add three files to step 1's targeted pytest list: tests/cli/commands/test_check_branch_status_auto_fixes.py, tests/workflows/fix_ci/test_core.py and tests/workflow_steps/test_phase_lines_rebase_merge.py.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
