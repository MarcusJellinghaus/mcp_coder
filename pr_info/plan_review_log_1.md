# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_5.md:98 — medium — No dialog test covers `jenkins_error` or both errors together. Only `github_error` is rendered, in the run-again test. The acceptance criteria require a greyed Jenkins reason and, when both parts fail, both reasons in the dialog. Add a test with a payload where both errors are set and `entries=()`, and assert that both reasons appear and "no history" does not.
pr_info/steps/step_1.md:1 — low — Step 1 is too small to stand alone: one shim export plus a count bump. Merge it into step 3, where `IssueIdentityMismatchError` is first used. The issue's own plan already puts it in the fetch step.
pr_info/steps/summary.md:65 — low — `history.py` gets two test files (`tests/hub/core/test_history.py` and `tests/hub/core/test_history_fetch.py`), but the knowledge base says one test file per module. Merge them into `test_history.py`, or state why they are split (for example the file-size limit).

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 98), add a dialog test with a payload where both `github_error` and `jenkins_error` are set and `entries=()`. The test asserts that both greyed reasons appear in the dialog and that the 'no history' text does not.
- Merge pr_info/steps/step_1.md into step 3, the fetch step where `IssueIdentityMismatchError` is first used. Move the shim export and the count bump into step 3, delete step 1, and renumber the remaining steps and every reference to them, including summary.md.
- In pr_info/steps/summary.md (around line 65) and the steps that create the tests, merge the planned `tests/hub/core/test_history_fetch.py` into `tests/hub/core/test_history.py` so `history.py` has one test file. If the file-size limit forces a split, keep both files and add a sentence to summary.md saying so.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
