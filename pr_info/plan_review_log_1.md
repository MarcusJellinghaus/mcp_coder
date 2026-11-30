# review-plan review log 1

## Round 1 — 2026-11-30

**Findings**:

pr_info/steps/step_2.md:59 — medium — The line-budget fallback is too small. On #1513's branch `tools/jenkins_watch.py` is already 599 lines, #1519 adds `--output`, this step adds about 35 lines and step 3 adds a docstring paragraph. Moving only `positive_float` and `since_arg` saves about 20 lines, so the file stays well over 600. Name a bigger move into the helpers, as the issue allows ("move code into the helpers if needed").
pr_info/steps/step_3.md:8 — low — Step 3 adds to the module docstring of `tools/jenkins_watch.py` after step 2's size check, but its prompt does not run `check_file_size`.
pr_info/steps/step_2.md:106 — low — The timers-reset test only checks `--idle`. The issue's Acceptance also lists `--report`, so add a `heartbeat` case (the look-back takes longer than `--report` while a build runs, and the result is not `heartbeat` at the first loop check).

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 59), replace the line-budget fallback with a larger move. The file starts at 599 lines on #1513's branch, #1519 adds `--output`, step 2 adds about 35 lines and step 3 adds a docstring paragraph, so moving only `positive_float` and `since_arg` (about 20 lines) is not enough. Name a specific, bigger block of `tools/jenkins_watch.py` to move into the helpers module so the file ends at or below 600 lines, as the issue allows.
- In pr_info/steps/step_3.md (around line 8), add a `check_file_size` run to the step's prompt after the module docstring of `tools/jenkins_watch.py` is extended, so the 600-line limit is checked again after step 3.
- In pr_info/steps/step_2.md (around line 106), add a `--report` case to the timers-reset test. Make the look-back take longer than `--report` while a build runs, and assert that the result at the first loop check is not `heartbeat`. This covers the issue's Acceptance requirement for `--report` as well as `--idle`.

**Changes**:

applied
applied
applied
applied
