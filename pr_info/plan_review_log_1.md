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

## Round 2 — 2026-11-30

**Findings**:

`pr_info/steps/step_2.md:60` — medium — Step 2 does two jobs in one commit. It moves four helpers unrelated to `--since` (`build_name`, `configured_executor_job`, `make_client`, `positive_float`, about 70 lines) into `jenkins_watch_since.py`, and it also adds the feature (`--since`, the `watch()` hooks, the `listed` suffix and about 12 tests). The refactoring principles say "move, don't change", so make the move its own step between step 1 and the feature step. The tests pass unchanged after it, and the feature diff stays reviewable.
`pr_info/steps/step_2.md:53` — low — `listed = utcnow()` is taken after `get_recent_builds` returns. A build that finishes while the listing request runs (seconds on a whole-server listing) ends before `listed`, so the `--since <listed>` restart skips it. The previous run only saw it running, so it is never reported. Read the clock before the call and keep the value only if the call succeeds.
`pr_info/steps/step_2.md:62` — low — #1519's plan has a fallback that moves `positive_float()` into `tools/jenkins_watch_output.py` if the watcher reaches 600 lines. Step 2 moves `positive_float` "unchanged, in every case" into `jenkins_watch_since.py`. Say what to do if #1519 already moved it: leave it there and import it, rather than moving it a second time or keeping two copies.

**Decisions**:

tasks

- In pr_info/steps/, split step 2 into two steps. Add a new move-only step between step 1 and the feature step. It moves `build_name`, `configured_executor_job`, `make_client` and `positive_float` unchanged into `tools/jenkins_watch_since.py`, updates the imports, and keeps the existing tests passing without changes. The feature step then adds only `--since`, the `watch()` hooks, the `listed` suffix and the new tests. Renumber the later steps and their cross-references to match.
- In pr_info/steps/step_2.md (around line 53), change the plan so the clock is read with `utcnow()` before `get_recent_builds` is called, and that value is stored as `listed` only if the call succeeds. Then a build that finishes during the listing request is still picked up after a `--since <listed>` restart. Add a test where a build finishes during the listing call and is reported after the restart.
- In pr_info/steps/step_2.md (around line 62), cover the case where #1519 has already moved `positive_float()` into `tools/jenkins_watch_output.py`. In that case, leave it there and import it from that module. Do not move it a second time, and do not keep a second copy in `jenkins_watch_since.py`.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-11-30

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
