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

## Round 2 — 2026-12-22

**Findings**:

`pr_info/steps/step_8.md:14` — high — Step 8 can't finish green as written. `tests/workflows/fix_ci/test_output_lines.py` (lines 113–117) runs the real alert gate with feedback that has only `unavailable`, `alerts` and `skipped`. Once `check_merge` calls `review_block`, `feedback["unresolved_threads"]` raises `KeyError`, `run_auto_merge` re-raises it and the fix-ci output test fails. Add the file to WHERE and TESTS and give its feedback dict the `unresolved_threads` and `changes_requested` keys.
`pr_info/steps/step_8.md:75` — high — The TESTS item leaves out `tests/workflow_steps/test_merge_alerts.py`. Its case `test_other_unavailable_sections_merge` (parametrized over `threads` and `comments`, line 379) expects an unreadable `threads` section to merge, which breaks the new rule. Step 7 rewrites that case through `run_auto_merge` or `check_merge`; step 8 must flip the `threads` variant to `review_read_failed` (no merge) and keep `comments` → merge. Add the file to WHERE and TESTS.
`pr_info/steps/step_6.md:38` — medium — The new hub chain drops warnings the hub path logs today through `run_auto_merge`: the alert-check failure with its detail, 409, 429, the `dirty`/`behind` skip, "Auto-merge failed: …" from `_failed`, and the head-mismatch skip. `_HubMerge` has no detail field until step 8, so after step 6 the reason for a failed alert check appears in no hub log. This contradicts `summary.md:65` ("log lines … stay"). Name the warnings `_merge_chain` keeps, at least the alert-check-failed detail, or narrow the summary's claim to the bot.
`pr_info/steps/step_4.md:80` — medium — `is_real_green` moves to `merge_check.py`, but its tests in `tests/workflow_steps/test_merge.py` (which imports `is_real_green`) aren't moved. Step 4 moves the other helper tests to `test_merge_check.py` so tests mirror the source layout. Move the `is_real_green` tests there too.

**Decisions**:

tasks

- In pr_info/steps/step_8.md, add tests/workflows/fix_ci/test_output_lines.py to WHERE and TESTS. In that file, add the `unresolved_threads` and `changes_requested` keys to the feedback dict the real alert gate uses (lines 113–117), so `review_block` does not raise KeyError once `check_merge` calls it.
- In pr_info/steps/step_8.md, add tests/workflow_steps/test_merge_alerts.py to WHERE and TESTS. In the rewritten `test_other_unavailable_sections_merge` case, the `threads` variant must now expect `review_read_failed` (no merge); the `comments` variant still expects a merge.
- In pr_info/steps/step_6.md (around line 38), list the warnings `_merge_chain` keeps logging on the hub path: the alert-check failure with its detail, 409, 429, the dirty/behind skip, the 'Auto-merge failed: …' line from `_failed`, and the head-mismatch skip. The hub must keep logging the reason a merge failed or was skipped, as summary.md:65 says. If `_HubMerge` needs a detail field for this, add it in step 6, not step 8.
- In pr_info/steps/step_4.md (around line 80), move the `is_real_green` tests from tests/workflow_steps/test_merge.py into test_merge_check.py together with the other moved helper tests, and update the import.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-22

**Findings**:

`pr_info/steps/step_6.md:66` — medium — The hub tests fake `find_single_pr`, `check_merge` and `squash_merge`, so two of the cases moved from `test_merge_repo_url.py` cannot be written as stated: "managers get the repo URL" and "green path merges with `commit_title`". No manager is built and no merge call is made under those fakes. State that these cases assert that the faked functions get `repo_url` and the PR. The `commit_title` check is already in `TestSquashMerge`.
`pr_info/steps/step_7.md:72` — medium — The `TestWaitForCodeScanning` cases that check only the gate's verdict are to be rewritten as `check_merge` cases in `test_merge_check.py`. They depend on fixtures that exist only in `test_merge_alerts.py` (`mocks`, `_feedback`, `_run`, the poll constants), and they test the wait in `merge_alerts`. The simpler fix is to call `run_alert_gate` directly and keep them in `test_merge_alerts.py`, next to `TestRunAlertGate`. That avoids copying the fixtures and matches the module they test.

**Decisions**:

dismiss

**Changes**:

dismiss
