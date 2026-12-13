# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

`pr_info/steps/step_1.md:56` — medium — `scrub_text` runs `_PAIR_RE` before `_TOKEN_RE`. `_PAIR_RE`'s value group stops at whitespace, so in `auth_token=Bearer abc.def` only `Bearer` is replaced and the token `abc.def` survives. Run `_TOKEN_RE` first, then `_PAIR_RE`, and add `token: Bearer <secret>` to the step 1 `scrub_text` tests.
`pr_info/steps/step_3.md:56` — medium — The window test only covers the missing-handler branch (`"log buffer unavailable"`). The production path is never exercised: the `isinstance(handler, RingBufferHandler)` check and `snapshot_since(0)[-LOG_TAIL_LINES:]`. Fix: put a `RingBufferHandler` holding one emitted record (with a planted secret) into `engine.log_handlers[LOG_BUFFER_ID]` and assert that its message appears in the dialog text and the secret does not.
`pr_info/steps/step_2.md:15` — low — `tests/hub/core/test_diagnostics_build.py` is a second test file for `diagnostics.py`, which goes against the planning principle "one test file per module". Either merge the builder tests into `tests/hub/core/test_diagnostics.py` or give a reason for the split (e.g. file size) in the plan.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 56), change `scrub_text` so it applies `_TOKEN_RE` before `_PAIR_RE`. Otherwise `auth_token=Bearer abc.def` leaves `abc.def` unredacted. Add a `scrub_text` test case for `token: Bearer <secret>` that asserts the whole secret is redacted.
- In pr_info/steps/step_3.md (around line 56), add a window test for the production path. Put a `RingBufferHandler` holding one emitted record with a planted secret into `engine.log_handlers[LOG_BUFFER_ID]`. Assert that the record's message appears in the dialog text and that the planted secret does not.
- In pr_info/steps/step_2.md (around line 15), move the planned builder tests from `tests/hub/core/test_diagnostics_build.py` into `tests/hub/core/test_diagnostics.py`, so `diagnostics.py` has a single test file.

**Changes**:

applied
applied
applied
applied
