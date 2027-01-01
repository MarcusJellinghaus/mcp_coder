# review-plan review log 1

## Round 1 — 2027-01-01

**Findings**:

`pr_info/steps/step_7.md:52` — high — `remember(folder, Answer.FAILED)` and the `recall == FAILED` SKIP are not limited to macOS, so on Windows with pywin32 (and on Linux) a failed delete or restart would be held for 30 minutes, although the issue requires unchanged Windows decisions. Record and apply waits only where `window_check` is not `None`, and add a Windows "no wait" test.
`pr_info/steps/step_7.md:71` — high — `ask` updates every "possibly open" session and calls `forget` on "not listed", so a question triggered by another session erases a `FAILED` wait and the failed action is asked about and retried before 30 minutes. A "not listed" answer must keep `FAILED` entries (only a silent "closed" or Force-delete clears them), with a test for this.
`pr_info/steps/step_7.md:36` — medium — Step 7 adds `window_remembered` but, unlike steps 1, 2 and 6, never adds it to `_flatten` and `_log_assessment`, which the issue and `summary.md` require. Add it to HOW and TESTS.
`pr_info/steps/step_5.md:69` — medium — Needs a human: the issue asks for recorded `code --status` fixtures, but the plan falls back to hand-written ones with an unverified process-list header. If the header is wrong, closed windows read as "can't tell" and are never cleaned up while tests still pass, so the owner should supply real output before implementation (already listed under open items in `summary.md`).

**Decisions**:

tasks

- In pr_info/steps/step_7.md (around line 52), record and apply waits (`remember(folder, Answer.FAILED)` and the `recall == FAILED` SKIP) only where `window_check` is not `None`, so Windows and Linux decisions stay unchanged. Add a Windows "no wait" test to TESTS.
- In pr_info/steps/step_7.md (around line 71), specify that a "not listed" answer in `ask` must keep `FAILED` entries, so a question triggered by another session cannot erase a wait; only a silent "closed" or Force-delete clears them. Add a test for this to TESTS.
- In pr_info/steps/step_7.md (around line 36), add `window_remembered` to `_flatten` and `_log_assessment` in HOW, as steps 1, 2 and 6 do for their fields and as summary.md requires. Cover it in TESTS.

**Changes**:

applied
applied

## Round 2 — 2027-01-01

**Findings**:

Done checking the plan against the code; writing the findings now.

`pr_info/steps/step_5.md:69` — medium — Needs a human (still open from round 1): the issue asks for recorded `code --status` fixtures, but the plan falls back to hand-written ones with an unverified process-list header. If the header is wrong, closed windows read as "can't tell" and are never cleaned up while all tests pass, so the owner should supply real Mac output before implementation.

**Decisions**:

dismiss

**Changes**:

dismiss
