# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_6.md:87` — high — The `outside-blocker` event can fire before the plan knows whether the blocker is an epic or a sub-issue of another epic. A blocker in a configured repo that isn't shown yet only gets cached a cache cycle (~70 s) after it joins the scope. Until then, `run_set` (`step_5.md:78`) has no labels or parent for it and sets `reason=""`, so it gets offered once and the dedupe never takes that back. This is the mcp-tools-py#323 case from #1945. Fix: hold the decision while a configured-repo blocker is not cached, and add a test for it in steps 5/6.
`pr_info/steps/step_8.md:24` — high — The "old installed tool" check gives a false positive when Jenkins is down at start. `status.md` and decision events are only produced after the start gate opens (`step_7.md:52-56`), and the gate needs Jenkins to be good (`step.py:79`). So with Jenkins down at start, `status.md` never appears and the skill tells the user to update mcp-coder and stops. The issue requires the run to survive a Jenkins outage at start. Fix: compute the plan and write `status.md` from GitHub data alone, also before the gate (decisions need no Jenkins), or have the skill check a different signal.
`pr_info/steps/step_7.md:1` — medium — Step 7 is too big for one commit. It wires the run set and scope, the `run.toml` reader, decision events with dedupe, `status.md` writing and the new done rule. It also removes the `--issues`/`--since`/`--watch-only` paths, rewrites many exact-output epic scenarios (WC-71/79/82/84/86/99, deletes WC-78/80), adds a new scenario file and edits contract rows. Split it, e.g. 7a: run set, scope, `run.toml`, extras removal, done rule, existing test updates; 7b: decision events, dedupe, `status.md`. That gives 9 steps, inside the issue's 8–10.
`pr_info/steps/step_7.md:52` — low — `_open` already returns `self._results(...)`, which calls `_decision_events`. Calling `_decision_events` in `_open` as well makes it run twice on the opening step. Call it in `_results` only.
`pr_info/steps/step_2.md:29` — low — `_listing_fresh` re-reads the `BUILD_LIST` fact and `jenkins_state`. `Watch.step` already keeps `self._state.listed_at` (the last good listing, `step.py:73-76`), so the check can simply be `listed_at` plus `LISTING_FRESH`, with no second fact lookup.
`pr_info/steps/step_3.md:39` — low — `--log-dir` is only rejected with `--epic` when it differs from the default. An explicit `--log-dir .scratch` is accepted silently, which goes against the contract row "`--log-dir` with `--epic` → exit 2" (`step_1.md:25`). Either say "rejected when not the default" in the contract or detect that the flag was given at all.

**Decisions**:

tasks

- pr_info/steps/step_5.md and step_6.md: when an outside blocker is in a configured repo and is not cached yet (no labels or parent known), hold the `outside-blocker` decision instead of emitting it with reason="". Emit it only once the cache entry exists and shows the blocker is not an epic or a sub-issue of another epic. Add a test where an uncached configured-repo blocker emits no event, then emits the right one after it is cached (the mcp-tools-py#323 case from #1945).
- pr_info/steps/step_7.md and step_8.md: compute the run set and plan, and write `status.md` with the decision events, from GitHub data alone, also before the Jenkins start gate opens. That way a Jenkins outage at start doesn't hide `status.md`, and the skill's 'old installed tool' check doesn't fire wrongly. Add a test with Jenkins down at start that asserts `status.md` is written and decisions are emitted.
- Split pr_info/steps/step_7.md into two steps. 7a: run set, scope, `run.toml` reader, removal of `--issues`/`--since`/`--watch-only`, the new done rule, and updates to existing tests and scenarios. 7b: decision events, dedupe, `status.md` writing, the new scenario file and contract rows. Renumber the later steps so the plan has 9 steps.
- pr_info/steps/step_7.md:52: call `_decision_events` only inside `_results`, not again in `_open`, so it runs once on the opening step.
- pr_info/steps/step_3.md:39 / step_1.md:25: make the `--log-dir` + `--epic` rule consistent. Either detect that `--log-dir` was given at all and exit 2, or change the contract row to 'rejected when not the default'. Make sure a test covers whichever behaviour you choose.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-21

**Findings**:

`pr_info/steps/step_2.md:43` — medium — The freshness guard only suppresses `stuck`/`waiting` while the listing is stale. `wait_from` keeps the time from before the outage, so a member at a pickup label through a Jenkins outage of at least `--idle` gets `EVENT: waiting` at the first fresh listing after recovery, before the coordinator has had a chance to dispatch. The issue asks for no false `waiting` right after an outage, and no test covers recovery. Fix: in epic mode, don't count time without a fresh listing towards the wait (e.g. raise `es.wait_from` to the first fresh listing after a stale spell). Add a test: pickup label held through a 10-min outage → no `EVENT: waiting` at `jenkins-back`. Then adjust test 3's "event prints once after wake" to match.
`pr_info/steps/step_9.md:22` — medium — The "old installed tool" check says only "no `status.md` in the run folder after the start", with no wait time or trigger. If the skill checks right after it launches the background watcher, the first GitHub read (CLI start, engine start, issue-cache fetch) is usually not done yet. The skill would then wrongly tell the user to update mcp-coder and stop at every start. Fix: give a concrete trigger, e.g. check once the follower reports the watcher's first line, or after a fixed bound such as 3 min.

**Decisions**:

tasks

- pr_info/steps/step_2.md:43: in epic mode, time without a fresh listing must not count towards the wait. After a stale spell, set `es.wait_from` to the time of the first fresh listing. Add a test: a member holds a pickup label through a 10-min Jenkins outage, and no `EVENT: waiting` is emitted at `jenkins-back`. Update test 3's 'event prints once after wake' to match.
- pr_info/steps/step_9.md:22: give the skill's 'old installed tool' check a concrete trigger. Check for `status.md` only after the follower reports the watcher's first output line, or after a fixed bound such as 3 min from launch. This stops the skill from telling the user to update mcp-coder at every start while the first GitHub read is still running.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-21

**Findings**:

`pr_info/steps/step_6.md:62` — medium — `work_graph`/`_node_order` (`links_work_order.py:18-52`) drops a member that is itself in `links.is_parent` (it has its own sub-issues, or `sub_issues_total > 0`). The node list only gets that member's children, and those are not run-set members. The plan only covers "members not in the cache go last". So a nested sub-epic member gets no `status.md` row and no decision events, which breaks "one row per member" and "`status.md` matches the GitHub state". Fix: put every cached member missing from `graph.nodes` after the ranked ones (as is done for uncached members), and add one fixture with a member that has its own sub-issue.

**Decisions**:

dismiss

**Changes**:

dismiss
