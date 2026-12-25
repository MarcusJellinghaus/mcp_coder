# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_2.md:57 — high — The TESTS item leaves out `tests/workflows/fix_conflict/test_output_lines.py`. Its `test_conflict_then_llm_failed_line_set` (line 244) checks for the old error text "still conflicting - rebase stopped on conflicts - 1 unfixed regression(s)…". This step changes that text, so the test fails unless it is updated. It is also the only end-to-end check (engine → fallback → verdict) that the new "still_failing" wording reaches the log message.
pr_info/steps/step_2.md:57 — high — The `verdict_for`/`verdict_abort` changes are only tested through `test_core.py`. Unit tests for these functions live in `tests/workflows/fix_conflict/test_steps.py` (`test_verdict_for`, `test_verdict_abort_*`), but the step doesn't add the `check_problem` cases there.
pr_info/steps/step_4.md:23 — high — `merge_verdict` gains a required `shas` argument and returns 3 values, which breaks `tests/workflows/fix_conflict/test_steps.py:80`. That test calls `merge_verdict(_run(), BRANCH, _OK) == (state, verdict)`. The step's TESTS item (lines 69–91) doesn't mention `test_steps.py`, and it has no unit tests for `find_merged_pr` and `end_as_merged`, which belong in that file.
pr_info/steps/summary.md:88 — medium — The "Tests modified" list leaves out `tests/workflows/fix_conflict/test_steps.py`, the test file for `steps.py`, where most of the changes go. It also says `test_output_lines.py` changes only "if it needs new patches", but step 2 does require changing it.
pr_info/steps/step_3.md:48 — medium — The TESTS item has no `test_steps.py` case for `merge_verdict(..., retry=True)`: a `dirty` state with retry should end the phase `ok` and still return the verdict. There is also no unit test for `log_second_round`. Only the end-to-end tests in `test_phase_lines.py`/`test_core.py` cover the new parameter.
pr_info/steps/step_4.md:52 — medium — `except Exception` in `find_merged_pr` also swallows GitHub rate-limit errors. The label code re-raises those with `raise_if_rate_limited(exc)`, so the plan should call it before logging the warning and moving on to the next SHA.
pr_info/steps/step_2.md:33 — low — The message `f"{verdict} - {reason} - {detail}"` repeats itself, e.g. "checks still fail, branch reset - checks still fail after the LLM's fixes - 2 unfixed regression(s); …". Leaving the verdict out of the message, or using a shorter verdict, would remove the repetition.

**Decisions**:

tasks

- In pr_info/steps/step_2.md TESTS item: add tests/workflows/fix_conflict/test_output_lines.py. Update test_conflict_then_llm_failed_line_set (around line 244) to expect the new 'still_failing' message text instead of the old 'still conflicting - rebase stopped on conflicts - 1 unfixed regression(s)…', and keep it as the end-to-end check (engine → fallback → verdict) that the new wording reaches the log message.
- In pr_info/steps/step_2.md TESTS item: add unit tests in tests/workflows/fix_conflict/test_steps.py for the check_problem cases of verdict_for (next to test_verdict_for) and verdict_abort (next to the test_verdict_abort_* tests).
- In pr_info/steps/step_4.md TESTS item: say that tests/workflows/fix_conflict/test_steps.py:80 must change for merge_verdict's new required `shas` argument and its 3-value return. Add unit tests for find_merged_pr and end_as_merged to test_steps.py.
- In pr_info/steps/summary.md 'Tests modified' list: add tests/workflows/fix_conflict/test_steps.py. Change the test_output_lines.py entry to say it must be updated (step 2 changes the expected message), not only 'if it needs new patches'.
- In pr_info/steps/step_3.md TESTS item: add a test_steps.py unit test that merge_verdict(..., retry=True) on a 'dirty' state ends the phase 'ok' and still returns the verdict. Add a unit test for log_second_round.
- In pr_info/steps/step_4.md find_merged_pr design (around line 52): inside the `except Exception` handler, call raise_if_rate_limited(exc) before logging the warning and moving on to the next SHA, the way the label code does, so rate-limit errors are not swallowed.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_4.md:43 — high — Step 4 has `core.py` import `get_latest_commit_sha` from `mcp_coder.mcp_workspace_git` and call it before and after each round (lines 28–29). The `workflow_scripts` import-linter contract (`.importlinter:92-114`) forbids `mcp_coder.workflows.fix_conflict.core` from importing `mcp_coder.mcp_workspace_git` directly, so lint-imports fails. Move the HEAD read into a step in `steps.py` (e.g. `head_sha(run) -> str | None`) and point the TESTS patch target `mcp_coder.workflows.fix_conflict.core.get_latest_commit_sha` (around line 72) at `steps` instead.
pr_info/steps/summary.md:51 — medium — The summary also says the per-round HEAD SHAs are "read in `core.py` with `get_latest_commit_sha`". That contradicts the workflow-script layering (scripts never call git), so it has to change together with step 4.
pr_info/steps/step_2.md:29 — low — Only the verdict paths get the check-problem wording. When the LLM rebase stopped on its checks and GitHub still reports the PR `clean`, `log_end_line` still prints "rebase did not complete (rebase stopped on conflicts - …)" through `plain_reason`. That is the misleading conflict wording the issue wants gone. It is an exit-0 path, though, and outside the acceptance list.

**Decisions**:

tasks

- In pr_info/steps/step_4.md: core.py must not import get_latest_commit_sha from mcp_coder.mcp_workspace_git, because the workflow_scripts import-linter contract (.importlinter:92-114) forbids it. Add a step in steps.py (e.g. `head_sha(run) -> str | None`) that wraps get_latest_commit_sha, and have core.py call that step before and after each round (lines 28-29 and 43). In the TESTS item (around line 72), change the patch target from mcp_coder.workflows.fix_conflict.core.get_latest_commit_sha to the steps module.
- In pr_info/steps/summary.md:51: say the per-round HEAD SHAs are read through the new steps.py step (e.g. head_sha), called from core.py, instead of being read in core.py with get_latest_commit_sha. This keeps the summary consistent with step 4 and the layering rule.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
