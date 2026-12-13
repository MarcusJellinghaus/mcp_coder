# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

`pr_info/steps/step_4.md:55` — medium — `MERGE_PR` gets `order=70`, the same as `MERGE`. The existing test `test_action_flags_and_registration` (`tests/hub/core/actions/test_merge.py:250`) asserts `orders.count(MERGE.order) == 1`, so step 4 fails its checks. Step 4 neither lists that test for update nor picks a free order (e.g. 71).
`pr_info/steps/step_5.md:52` — low — `comment["id"] == 0` raises `KeyError` when `IssueManager.add_comment` returns its documented empty dict (repository unavailable). The status bar then shows "ask dependabot error: 'id'" instead of the failure message. Read it with `comment.get("id")` and treat a missing or 0 id as failure.
`pr_info/steps/step_3.md:30` — low — `summary_text(issues, prs)` is defined as identical to `attention_text`, giving two functions for one rule. Keep one and update the callers and tests (KISS).

**Decisions**:

tasks

- In pr_info/steps/step_4.md (~line 55), give MERGE_PR a free order value (e.g. 71) instead of 70, which MERGE already uses, so test_action_flags_and_registration (tests/hub/core/actions/test_merge.py:250, asserting orders.count(MERGE.order) == 1) still passes. Also state that the test must stay green.
- In pr_info/steps/step_5.md (~line 52), change the dependabot comment success check from comment["id"] == 0 to comment.get("id"). Treat a missing or 0 id as failure and show the failure message, so the empty dict IssueManager.add_comment returns when the repository is unavailable cannot raise KeyError. Add a test case for an empty-dict return.
- In pr_info/steps/step_3.md (~line 30), drop summary_text(issues, prs) because it duplicates attention_text. Use attention_text everywhere and update the callers and tests in the plan to match.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
