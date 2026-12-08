# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_6.md:103 — medium — The test "pickup label with a waiting executor build → no waiting line, no stuck" has no way to end. With `waiting()` always True, `wait_reason` stays None, so the `--idle` gate keeps `watched` True. No build runs, so there is no heartbeat either, and on `FakeClock` the watch loops forever and the test hangs. Give the test an end condition, e.g. `waiting=[True, False]` (then the waiting line and `RESULT: idle`) or a later read that sets a human label.
pr_info/steps/step_3.md:122 — low — The `Entry.read_at` property (in `watch_issues.py`) is tested in `test_watch_stuck.py`, not in `test_watch_issues.py`. The summary lists `test_watch_issues.py` as modified, but no step touches it. Move the property test to `test_watch_issues.py` so tests mirror the source.
pr_info/steps/step_5.md:42 — low — The step says `client_listing` is `MagicMock(spec=JenkinsClient)` "as today", but today it is a bare `MagicMock()` (`tests/jenkins_tools/test_watch.py:76`). Say plainly that the step adds `spec=JenkinsClient`, which the issue's "explicit client setup" requirement needs.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 103), give the test 'pickup label with a waiting executor build → no waiting line, no stuck' an end condition so it cannot loop forever on FakeClock. For example, use waiting=[True, False] and expect the waiting line followed by 'RESULT: idle', or add a later read that sets a human label. Update the expected output to match.
- In pr_info/steps/step_3.md (around line 122), put the test for the Entry.read_at property in tests/jenkins_tools/test_watch_issues.py instead of test_watch_stuck.py, so the tests mirror watch_issues.py. Make sure a step lists test_watch_issues.py as modified, matching the summary.
- In pr_info/steps/step_5.md (around line 42), replace the 'as today' wording. State that this step changes client_listing from a bare MagicMock() (tests/jenkins_tools/test_watch.py:76) to MagicMock(spec=JenkinsClient), as the issue's explicit client setup requirement asks.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_6.md:126` — low — The new mixed-entries `--idle` test ("A waiting pickup, B busy with a running build → no `idle`") doesn't test the gate. B's running build already resets the global idle timer through `touch_running`, so the test passes even if the `watched` gate ignores `wait_reason` entirely. To cover the decided rule ("idle only when every entry is idle or waiting-pickup"), give B a non-waiting label with no running build instead, e.g. `status-10:pr-created` (never times out in list mode) next to A's waiting pickup with a short `--idle`, and assert there is no `idle`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 126), make the mixed-entries --idle test actually exercise the watched gate. B's running build resets the idle timer through touch_running, so the current test passes even without the gate. Instead, give entry B a non-waiting label with no running build (e.g. status-10:pr-created, which never times out in list mode), next to A's waiting pickup with a short --idle, and assert there is no 'idle' result.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

`pr_info/steps/step_6.md:107` — medium — The M3 watch test doesn't say which label the implement build's console log should carry. If the fake log has any status label, `on_finished` records it: a different label resets `status_first_seen_at` through `check_labels`, and the same label moves it to the build end through `max(...)`. Either way M3 can't fire and the test never ends. State that the fake log of this build has no label change.

**Decisions**:

dismiss

**Changes**:

dismiss
