# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_1.md:114` — medium — The updated `test_sample_stacks_covers_ui_and_hub_threads` will assert `--- hub-test-0 --- idle`. But the `named_thread` fixture yields as soon as `thread.start()` returns, and at that point the thread may not have reached `Condition.wait` yet: it can still be in `Event.wait` or `Thread.run`. The idle assertion is then racy and the test can fail intermittently. Add the poll-until-top-frame wait that the step plans for its unit tests (≤ 2 s, before calling `sample_stacks`) to this fixture or test.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 114), update the plan for `test_sample_stacks_covers_ui_and_hub_threads` so the test does not race the `named_thread` fixture. Before it calls `sample_stacks` and asserts `--- hub-test-0 --- idle`, the test or fixture must poll until the thread's top frame is the `Condition.wait` idle frame, with a timeout of at most 2 s. Reuse the poll-until-top-frame helper the step already plans for its unit tests.

**Changes**:

applied
applied

## Round 2 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
