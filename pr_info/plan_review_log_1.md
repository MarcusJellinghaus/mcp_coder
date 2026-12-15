# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_3.md:61 — high — `quiet_since` is computed from the current `now` on every 10 s poll, but growth is only detected at the 5-min checks. Each check slips by up to one poll interval, so the 12th check after the last growth lands up to ~2 min after `grown_at + quiet_after`. A build that wrote output after the 11th check gets flagged DARK_RED until that 12th check runs. That is a false flag, which the plan says cannot happen (summary.md:15), and the `mcp-coder watch` front-end (#1876) could report a false `stalled` result from it. Fix: compute quiet against the time of the last completed check (`self._last_check - p.grown_at >= quiet_after`), not against `now`. Add a step-3 test where growth happens between the 11th and 12th check.
pr_info/steps/step_3.md:51 — medium — A `JenkinsError` leaves the state unchanged, so `grown_at` stays old. If progress requests keep failing for one build (timeouts, 404), it is flagged "no log output for N min" after 60 min even though its log was never read. That is a false flag caused by read errors. Fix: don't mark a build quiet while its last check failed, e.g. keep a `failed` flag on `_Progress` and give `quiet_since` None while it is set. Add a step-3 test for it.
pr_info/steps/step_3.md:66 — low — When the first read from offset 0 fails (e.g. the 30 s timeout on a very large log), no state is stored. The full-log read is then retried every 5 min, which breaks "No repeated full console-log download" in the issue's "Done when". Decide whether a failed first read is retried, and state it in the plan.
pr_info/steps/step_5.md:27 — low — `diagnostics.py` does not import `JENKINS_CELL` today, and the relative path from `hub/core/diagnostics.py` is `.assess.jenkins_cell`, not `..assess.jenkins_cell`. Change "Keep the import" to "Add the import from `.assess.jenkins_cell`".
pr_info/steps/step_1.md:44 — low — `tests/hub/core/footer/test_basic.py` has three segment-list assertions, not two. The third is `test_segment_orders_are_distinct_and_zones_as_listed`, which checks the `(id, order, zone)` tuples and needs `("agents_offline", 46, "centre")`.

**Decisions**:

tasks

- pr_info/steps/step_3.md:61 — Compute quiet against the time of the last completed 5-min check, not the current poll's `now`. Use `self._last_check - p.grown_at >= quiet_after` so the result cannot slip by up to one poll interval. Add a step-3 test where log growth happens between the 11th and 12th check, and assert the build is not flagged DARK_RED before the 12th check runs.
- pr_info/steps/step_3.md:51 — Stop a build being marked quiet while its last progress check failed with `JenkinsError`. Add a `failed` flag to `_Progress`: set it when a check fails and clear it on the next successful read. Make `quiet_since` return None while the flag is set. Add a step-3 test: progress reads keep failing for 60+ min, and the build must not be flagged 'no log output for N min'.
- pr_info/steps/step_3.md:66 — State in the plan what happens when the first read from offset 0 fails, e.g. on a timeout. It must not repeat a full console-log download every 5 min, as the issue's 'Done when' requires. For example: record the failed attempt in state and do not retry the full read, or retry it a bounded number of times. Add a matching step-3 test.
- pr_info/steps/step_5.md:27 — Replace 'Keep the import' with 'Add the import of `JENKINS_CELL` from `.assess.jenkins_cell`'. `diagnostics.py` does not import it today, and the correct relative path from `hub/core/diagnostics.py` is `.assess.jenkins_cell`.
- pr_info/steps/step_1.md:44 — Change the plan to say `tests/hub/core/footer/test_basic.py` has three segment-list assertions to update, not two. Add `test_segment_orders_are_distinct_and_zones_as_listed`, whose expected `(id, order, zone)` tuples need `("agents_offline", 46, "centre")`.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
