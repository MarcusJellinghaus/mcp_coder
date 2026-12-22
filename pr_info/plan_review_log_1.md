# review-plan review log 1

## Round 1 — 2026-12-22

**Findings**:

`pr_info/steps/step_7.md:10` — high — Step 7 deletes `_check_alert_gate`, but `tests/workflow_steps/test_merge_alerts.py` imports it and calls it directly about 14 times (`TestCheckAlertGate`, `TestWaitForCodeScanning`). That file is not in WHERE or TESTS, so after step 7 it fails on import and its project-directory alert-outcome coverage is lost. Add it to step 7: turn these cases into `run_auto_merge` cases with `run_alert_gate` scripted, or into `check_merge` cases in `test_merge_check.py`. Keep `TestRunAutoMergeRealGate` and point its patch targets at `merge_check`.
`pr_info/steps/step_7.md:71` — high — The TESTS item does not match the step: it changes `_check_alert_gate`-based tests only in `test_merge.py` and `test_merge_reasons.py`, while `_check_alert_gate` is also called in `test_merge_alerts.py`. The step cannot end green as written.
`pr_info/steps/step_4.md:79` — medium — `test_merge_helpers.py` tests `check_ci_on_sha`, `pr_head_sha` and `squash_merge`, which this step moves to `merge_check.py`. The plan keeps that file with new patch targets and also adds `squash_merge` tests to `test_merge_check.py`. The result is duplicate tests, against "tests mirror source structure". Move `TestCheckCiOnSha`, `TestPrHeadSha` and `TestSquashMerge` into `test_merge_check.py` and delete `test_merge_helpers.py`.
`pr_info/steps/step_8.md:43` — low — The new OUTPUT line inside `check_merge` ("Auto-merge: PR #%d has unresolved review threads …") is also logged for `merge-pr`, where it says "Auto-merge". It also contradicts step 5's docstring "logs nothing of its own". Either log the line in the bot's `_check_outcome`, which is where the issue asks for it, or state that every caller logs it.
`pr_info/steps/step_9.md:36` — low — The precondition that brings any leftover `complexity baseline, #1891` function to C901 ≤ 15 is a "verify everything" fallback. Steps 1, 2 and 7 each already remove their `noqa`. Drop the precondition and the search lines in ALGORITHM (lines 32–33).

**Decisions**:

tasks

- In pr_info/steps/step_7.md, add tests/workflow_steps/test_merge_alerts.py to WHERE and TESTS: rewrite the TestCheckAlertGate and TestWaitForCodeScanning cases that call _check_alert_gate directly, either as run_auto_merge cases with run_alert_gate scripted or as check_merge cases in test_merge_check.py, so the project-directory alert-outcome coverage stays. Keep TestRunAutoMergeRealGate and point its patch targets at merge_check.
- In pr_info/steps/step_7.md, update the TESTS item (around line 71) to list every file that uses _check_alert_gate: test_merge.py, test_merge_reasons.py and test_merge_alerts.py. The step must be able to finish with all tests passing.
- In pr_info/steps/step_4.md (around line 79), move TestCheckCiOnSha, TestPrHeadSha and TestSquashMerge from test_merge_helpers.py into test_merge_check.py and delete test_merge_helpers.py, so the squash_merge tests are not duplicated and the tests mirror the source layout.
- In pr_info/steps/step_8.md (around line 43), log the 'Auto-merge: PR #%d has unresolved review threads …' OUTPUT line in the bot's _check_outcome, not inside check_merge. merge-pr then no longer logs an 'Auto-merge' message, and step 5's 'logs nothing of its own' docstring stays true.
- In pr_info/steps/step_9.md, drop the precondition that brings leftover 'complexity baseline, #1891' functions to C901 ≤ 15, and drop the matching search lines in ALGORITHM (lines 32–33). Steps 1, 2 and 7 already remove their noqa comments.

**Changes**:

applied
applied
applied
applied
applied
applied
