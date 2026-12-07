# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

pr_info/steps/step_3.md:45 — medium — Replacement issues are returned only on the normal and rate-limit paths. On the handled-error path (`JenkinsError`, `DispatchLockError`, `ValueError`) they are dropped, although records can exist there and the coordinator has already patched the cache. Two real cases: a `STARTED` dispatch followed by a `JenkinsError` from `_recheck_after_delay` or the trust gate, and park records from repo 1 followed by a `JenkinsError` in repo 2's capacity check. This breaks the AC "dispatched and parked issues show their new label without a GitHub read". Return `issues` on every handled path and add a test for "records, then `JenkinsError`".
pr_info/steps/step_4.md:27 — low — The warn-once filter goes on the whole `mcp_coder.workflows.coordinator.cycle` logger. Recurring ERRORs on that logger, such as "Failed processing issue #N: …" and "Cache failed for … using direct fetch", would then show only once per hub run. That conflicts with the rule in `warn_once.py`'s docstring that recurring failures must show again. Either note this trade-off in the docstring update or accept it explicitly.
pr_info/steps/step_2.md:81 — low — A persistent cycle-level error logs `"bot cycle failed: <exc>"` at WARNING on `mcp_coder.hub.bot` every minute (60 lines/hour), and that logger is outside warn-once. The likeliest cause is missing Jenkins credentials (`ValueError` from `create_jenkins_client`). Log it only when it changes, using the same rule as the lock-skip line.
pr_info/steps/step_2.md:131 — low — The `CYCLES` pinning test checks only name, toggle, cost and interval. The autouse guard replaces `_dispatch` and `_client_factory` on the registered instance, so the required wiring (`dispatch=run_dispatch_cycle`, `client_factory=create_jenkins_client`) is never asserted. Have the guard record the originals, or assert the wiring before patching.
pr_info/steps/step_1.md:56 — low — The `test_settings_ui.py` case calls a lambda the test defines itself, so it tests no production code. Drop it and keep the `SHOW.disabled is None` check and the `RepoDialog` tests.
pr_info/steps/summary.md:74 — low — `test_launch_bot_records.py` is a second test file for the module `cycles/launch_bot.py`. This goes against the knowledge base rule "one test file per module". Merge it into `test_launch_bot.py`, or give a reason for the split.

**Decisions**:

tasks

- pr_info/steps/step_3.md:45 — Return the replacement `issues` on every handled-error path (`JenkinsError`, `DispatchLockError`, `ValueError`) as well as on the normal and rate-limit paths, so records collected before the error still reach the cache. Add a test step for 'records collected, then `JenkinsError`'. Cover both cases: a STARTED dispatch followed by a `JenkinsError` from `_recheck_after_delay` or the trust gate, and park records from repo 1 followed by a `JenkinsError` in repo 2's capacity check.
- pr_info/steps/step_4.md:27 — In the step's `warn_once.py` docstring update, state the trade-off: putting the warn-once filter on the whole `mcp_coder.workflows.coordinator.cycle` logger means recurring ERRORs such as 'Failed processing issue #N' and 'Cache failed for … using direct fetch' show only once per hub run. Explain why this is accepted despite the 'recurring failures must show again' rule.
- pr_info/steps/step_2.md:81 — Change the plan so the persistent 'bot cycle failed: <exc>' WARNING on `mcp_coder.hub.bot` is logged only when the error changes, using the same rule as the lock-skip line, instead of once every cycle.
- pr_info/steps/step_2.md:131 — Extend the `CYCLES` pinning test so it asserts the registered instance's wiring (`dispatch=run_dispatch_cycle`, `client_factory=create_jenkins_client`). Either have the autouse guard record the originals before patching, or assert the wiring before the guard patches them.
- pr_info/steps/step_1.md:56 — Drop the `test_settings_ui.py` case that calls a lambda the test defines itself. Keep the `SHOW.disabled is None` check and the `RepoDialog` tests.
- pr_info/steps/summary.md:74 — Merge the planned `test_launch_bot_records.py` into `test_launch_bot.py`, so `cycles/launch_bot.py` has one test file (knowledge-base rule 'one test file per module'). Update every step that references the separate file.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
