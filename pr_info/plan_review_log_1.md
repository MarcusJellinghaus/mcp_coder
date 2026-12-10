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
