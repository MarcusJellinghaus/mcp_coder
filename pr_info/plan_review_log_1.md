# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:36` — high — The plan says no other code reads the 3-min value, which is wrong. `src/mcp_coder/hub/core/footer/rate_limit.py:49` (`_stretch_line`) computes `int(IssueCacheSource.interval.total_seconds() // 60)`. At 70 s the tooltip would show "polls every 1 min" and "polls every 2 min instead of 1". It would also break `tests/hub/core/footer/test_rate_limit.py:105,114,133`, which assert "3 min". Step 1 must make the formatter handle seconds (e.g. "70 s") and update those tests. Its targeted pytest run would not catch this.
`pr_info/steps/summary.md:64` — medium — The Files table leaves out `src/mcp_coder/hub/core/footer/rate_limit.py` and `tests/hub/core/footer/test_rate_limit.py`, which the interval change affects (see the finding above).
`pr_info/steps/step_3.md:31` — medium — `from ..cycles.launch_bot import CYCLE_NAME` would be the first time anything in `hub/core/sources` imports from `hub/core/cycles`. Today only `actions`, `assess` and `footer` do. It also loads the heavy `launch_bot` dependencies (`workflows.coordinator.*`, `label_config`, `repo_config`) into `build_refresh` just to get one string. Define the cycle name where sources may import it, or use a local constant with a comment.
`pr_info/steps/summary.md:83` — low — The acceptance item "steady-state GitHub requests (core / search / GraphQL) stated in the PR" has no step or tracker task that owns it. The plan only notes that a live run is needed, so the measurement could be skipped when the PR is written.

**Decisions**:

tasks

- Update pr_info/steps/step_1.md: remove the claim that no other code reads the 3-min interval. Add the change to `_stretch_line` in src/mcp_coder/hub/core/footer/rate_limit.py:49 so it formats the IssueCacheSource interval correctly below one minute and at non-whole minutes (e.g. "70 s"), not with integer minutes. Add the update of the "3 min" assertions in tests/hub/core/footer/test_rate_limit.py (lines ~105, 114, 133) to the new wording. Add tests/hub/core/footer/test_rate_limit.py to step 1's targeted pytest run.
- Add src/mcp_coder/hub/core/footer/rate_limit.py and tests/hub/core/footer/test_rate_limit.py to the Files table in pr_info/steps/summary.md.
- Change pr_info/steps/step_3.md so build_refresh in hub/core/sources does not import CYCLE_NAME from ..cycles.launch_bot. Define the cycle-name constant in a lightweight module that sources may import (and have launch_bot import it from there), or use a local constant in sources with a comment naming the source of truth.
- Add a task to the plan (the step that prepares the PR, or the tracker) that owns the acceptance item in pr_info/steps/summary.md:83: run the hub live, measure the steady-state GitHub requests (core / search / GraphQL) and record the numbers for the PR description.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`pr_info/steps/step_2.md:85` — medium — Step 2 says to copy about 90 lines of fakes from `tests/hub/core/sources/test_jenkins_finished.py:78-165` (`FakeClient`, `Factory`, `Mtime`, `CacheFactory`, `Harness`, `_harness`) into the new test file. That duplicates test code; import them, or move them to a shared helper and extend `FakeClient` with a scripted `queued_labels` summary there. The existing `FakeClient.get_executor_summary` always returns an idle server with no queue.
`pr_info/steps/step_3.md:69` — low — It is unclear where `_failures` gets trimmed. If the existing `self._failures = {... if k in listed}` line moves into `_finished_todo` with the finished-build code, the started-pair back-off is wiped on every poll. State that the trim runs in `poll` over both listed sets, or in neither helper. Test 10 would catch it, but only after the code is written.
`pr_info/steps/summary.md:58` — low — The M2 mismatch rule lives in `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`, not `label_mismatch.py`. The plan copied the wrong filename from the issue.

**Decisions**:

tasks

- Change pr_info/steps/step_2.md: drop the instruction to copy the fakes from tests/hub/core/sources/test_jenkins_finished.py:78-165. Instead, move FakeClient, Factory, Mtime, CacheFactory, Harness and _harness into a shared test helper (e.g. a conftest.py or helper module under tests/hub/core/sources/) and import them in both test files. Extend FakeClient there so get_executor_summary can return a scripted summary with queued_labels, keeping the current idle default.
- Clarify pr_info/steps/step_3.md (~line 69): the `_failures` trim runs once in `poll`, over the union of the finished and started listed sets. It does not go inside `_finished_todo` or the started helper, so the started-pair back-off is not wiped on every poll.
- Correct pr_info/steps/summary.md:58: the M2 mismatch rule is in src/mcp_coder/hub/core/assess/jenkins_mismatch.py, not label_mismatch.py. Fix any other references to the wrong filename in the plan.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

`pr_info/steps/step_3.md:139` — medium — Test fixtures say to "copy" `FakeRefresh` (and in practice `FakeManagers`, `_source`) from `tests/hub/core/sources/test_build_refresh.py`. That duplicates test fakes, which round 2 ruled out for the Jenkins fakes in step 2. To be consistent, import them from `test_build_refresh.py` or move them into a shared helper such as `build_refresh_fakes.py`.

**Decisions**:

dismiss

**Changes**:

dismiss
