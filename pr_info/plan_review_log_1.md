# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

pr_info/steps/step_3.md:250 — high — The front-end independence test can't produce rows as planned. `build_engine` has no way to inject a registry, and in step 3 it defaults to `_empty_registry`, so the Show filter drops every issue and `RowFacts` has no `RepoRef`. `ROW_SELECTORS` is also empty until step 6, and the test only monkeypatches a fake source and a fake action. Add a fake selector, plus a registry seam: a `build_engine` keyword, or a temporary `config.toml` through a monkeypatched `get_config_file_path`.
pr_info/steps/step_5.md:27 — medium — From step 5 on, `build_engine` wires `RegistryLoader().current`, so every unit test that uses `build_engine` (step 3 front-end independence, step 4 log handlers) reads the user's real `~/.mcp_coder/config.toml`. Those tests aren't hermetic, and in CI (no config) they get no rows. Also, `config_path=get_config_file_path` is bound as a default argument at import time, so monkeypatching `user_config.get_config_file_path` changes what `load_config` reads but not the path whose mtime is checked. Look the path up at call time and have these tests use a temporary config.
pr_info/steps/step_8.md:51 — medium — The probe finds duplicate sessions by counting rows in the raw `STATUS_ROWS`, but the hub's duplicate rule counts `SESSIONS` parts not in `to_be_deleted`. `status_rows` drops closed-issue sessions whose folder is missing, and the hub still counts them. So a key can appear once in raw while its row shows `duplicate sessions`, and the next-action assertion fails falsely. Skip keys whose row's `next_action` is `duplicate sessions`, or use the hub's own count.
pr_info/steps/step_3.md:246 — medium — One acceptance criterion has no test: "after a status change, a contributor sees the new status as just seen in the same publish". The plan only tests that the engine records `first_seen`. Add a small shared helper (stored pair vs. resolved status → age) or a fake-contributor test that reads `ctx.memory` during the publish where the status changes.
pr_info/steps/step_3.md:248 — medium — Another acceptance criterion has no test: "in All, expensive sources still cover only `PollContext.active_keys`". Add a case where a fake source checks that `active_keys` leaves out keys only `all_open` picked after `set_view_mode("all")`.
pr_info/steps/summary.md:90 — medium — All tests sit flat in `tests/hub/` (e.g. `test_issue_cache_source.py` for `hub/core/sources/issue_cache.py`). That breaks the knowledge-base rule that test structure mirrors source structure. Use `tests/hub/core/...` paths; `tests/hub/conftest.py` still applies there.
pr_info/steps/step_4.md:80 — low — The plan says `refresh()` during a rate-limit pause resolves to PAUSED, without limiting that to `github` sources. The pause only covers `github` sources and cycles, so `refresh("sessions")` (a local source) should still run.
pr_info/steps/step_4.md:127 — low — The acceptance criterion "a hanging fake source never blocks `run_action` or a publish" is only covered by the `stop()` timing test. Add an assertion that an action and a publish complete while a fake source hangs.
pr_info/steps/step_1.md:5 — low — Steps 1–6 add many fields and protocol slots that nothing uses yet, but `vulture_whitelist.py` entries are planned only in step 7. That makes vulture fail in steps 1–6 and contradicts summary.md:114, which says to add entries in every step. Say per step that whitelist entries are added in that step.

**Decisions**:

tasks

- pr_info/steps/step_3.md (~line 250): make the front-end independence test able to produce rows. Add a registry seam to `build_engine`: a keyword argument such as `registry_provider`, defaulting to the step-specific registry. The test passes a fake registry whose `RepoRef` matches the fake source's issues. The test also registers a fake row selector, because `ROW_SELECTORS` is empty until step 6, so the Show filter keeps issues and `RowFacts` carry a `RepoRef`. Describe both in the test plan.
- pr_info/steps/step_5.md (~line 27): keep `build_engine` tests hermetic after `RegistryLoader().current` is wired in. Have the loader look up the config path at call time, not through a `config_path=get_config_file_path` default bound at import. Then a monkeypatched `get_config_file_path` changes both the mtime check and `load_config`. Say that the tests in step 3 (front-end independence) and step 4 (log handlers) use the registry seam or a temporary `config.toml`, so they never read the user's real `~/.mcp_coder/config.toml`.
- pr_info/steps/step_8.md (~line 51): fix the probe's duplicate-session check so it matches the hub's own rule. Duplicates are counted over `SESSIONS` parts not in `to_be_deleted`; raw `STATUS_ROWS` drops closed-issue sessions whose folder is missing. Either skip keys whose row `next_action` is `duplicate sessions`, or compute the count the same way the hub does, so the next-action assertion cannot fail falsely.
- pr_info/steps/step_3.md (~line 246): add a test for the acceptance criterion 'after a status change, a contributor sees the new status as just seen in the same publish'. Use either a fake contributor that reads `ctx.memory` during the publish where the status changes and asserts age ≈ 0 for the new status, or a small shared helper (stored pair vs. resolved status → age) with a unit test.
- pr_info/steps/step_3.md (~line 248): add a test for the acceptance criterion 'in All, expensive sources still cover only `PollContext.active_keys`'. After `set_view_mode("all")`, a fake source asserts that `active_keys` leaves out keys that only `all_open` picked up.
- pr_info/steps/summary.md (~line 90) and every step file that lists test paths: put tests in a tree that mirrors the source tree, e.g. `tests/hub/core/sources/test_issue_cache.py` for `hub/core/sources/issue_cache.py`, not flat under `tests/hub/`. Note that `tests/hub/conftest.py` still applies to the subfolders.
- pr_info/steps/step_4.md (~line 80): limit the rule 'refresh() during a rate-limit pause resolves to PAUSED' to `github` sources. Say that a refresh of a local source (e.g. `refresh("sessions")`) still runs during the pause, and add a test case for it.
- pr_info/steps/step_4.md (~line 127): add an assertion for the acceptance criterion 'a hanging fake source never blocks `run_action` or a publish'. While a fake source hangs, an action completes and a publish happens, both within a short timeout. Keep the existing `stop()` timing test as well.
- pr_info/steps/step_1.md (~line 5) and steps 2–6: say per step that `vulture_whitelist.py` gets entries in that same step for every field and protocol slot added but not yet used, as summary.md:114 says. Remove the wording that defers whitelist entries to step 7.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

pr_info/steps/step_3.md:56 — medium — `mark_error(producer, …)` marks only the producer's row facts and global facts (the test at step_3.md:246 says the same). The `issue_cache` source returns its data as `issues`, not as `facts`, so a failing `issue_cache` run (a non-rate-limit exception in `poll`) never sets `Fact.error` on the issue facts. The issue cells then don't grey, which breaks the failing-run rule ("sets `Fact.error` on its existing facts (they grey)"). Have `mark_error` also mark the issue facts of the repos the producer replaces (e.g. when `producer == "issue_cache"`), and add a `test_state.py` / `test_engine_sources.py` case for it.
pr_info/steps/summary.md:115 — low — The per-step check list has no `run_tach_check`, but the acceptance criteria require `tach check` to pass with #1562's contracts unchanged. Add it to the list.
pr_info/steps/step_8.md:50 — low — `canon[repo.casefold()]` raises `KeyError` when a `STATUS_ROWS` row belongs to a repo with no cached issue (e.g. a repo that failed on the first run). The probe would crash instead of skipping keys without cached `IssueData`. Use `.get` and skip those keys, or map the repo through the registry.

**Decisions**:

tasks

- pr_info/steps/step_3.md (~line 56): extend `mark_error(producer, …)` so a failing `issue_cache` run also greys the issue cells. When the producer supplies issues rather than facts (e.g. `producer == "issue_cache"`), set `Fact.error` on the issue facts of the repos that producer replaces, in addition to its row facts and global facts. Update the description near line 246 to match, and add a case to `test_state.py` or `test_engine_sources.py`: a non-rate-limit exception in `issue_cache.poll` must set `Fact.error` on the existing issue facts.
- pr_info/steps/summary.md (~line 115): add `run_tach_check` to the per-step check list. The acceptance criteria require `tach check` to pass with the #1562 contracts unchanged.
- pr_info/steps/step_8.md (~line 50): stop the probe from raising `KeyError` on rows from repos with no cached issues. Replace `canon[repo.casefold()]` with a `.get` lookup, or map the repo through the registry, and skip any `STATUS_ROWS` key that has no cached `IssueData`.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-06

**Findings**:

pr_info/steps/step_3.md:194 — high — `refresh(source, full=True)` loses the `full` flag when the source is already running. The algorithm sets only `item.rerun = True`, and `ItemState` (step_3.md:68) has no field that stores `full`, so the queued re-run polls with `full=False`. A Full refresh pressed during a long `issue_cache` run then becomes an incremental poll, which can return cached data without a fetch inside the 60 s duplicate-protection window. This breaks R-73 and the acceptance criterion that `full_refresh` reaches the source as `PollContext.full`. Fix: add `rerun_full: bool` to `ItemState`, OR it with each queued request's flag, pass it to the restart, and add a test: `refresh(src, full=True)` while `src` is running gives a follow-up poll with `full=True`.
pr_info/steps/step_3.md:102 — medium — `CycleRunner` keeps "one stop Event per cycle", but no step clears or replaces that event. `stop_empty` sets it when a launch toggle goes off. If it is reused, the toggle back on starts every later run with `stop` already set, so the cycle returns at once forever. Fix: create or clear the event in `start_due` for each run, and add a test: toggle off, then on, and the next run gets an unset `stop`.
pr_info/steps/step_3.md:255 — medium — No test covers the acceptance criterion "the merge lock is held only for the merge and the `RowMemory` update; the publish pipeline, `status_rows` and I/O run outside it". Fix: have the counting fake `status_rows` (or a fake contributor or link builder) in `test_publish.py` / `test_engine_sources.py` assert that `EngineState.lock.locked()` is False while it runs.

**Decisions**:

tasks

- pr_info/steps/step_3.md (~line 194, with `ItemState` at ~line 68): keep the `full` flag when `refresh(source, full=True)` is queued behind a running source. Add `rerun_full: bool` to `ItemState`, OR each queued refresh's `full` flag into it, pass it as `PollContext.full` when the re-run starts, and reset it afterwards. Add a test: call `refresh(src, full=True)` while `src` is running; the follow-up poll must get `full=True`.

**Changes**:

applied
applied

## Round 4 — 2026-12-06

**Findings**:

pr_info/steps/step_3.md:103 — high — The `CycleRunner` keeps one stop `Event` per cycle, and no step ever clears or replaces it. `stop_empty` sets it when a launch toggle goes off. If the user turns the toggle off and then on again, every later run starts with `stop` already set and returns at once, so launching (F1) and dispatch (F4) stay silently dead until the hub restarts. Round 3 raised this as medium and nothing was changed; it is raised as high here because no H1a test can catch it (no cycles are registered) and the steps that depend on it inherit the bug. Fix: create a fresh `Event` (or clear the old one) in `start_due` for each run, and add a `test_engine_cycles.py` case: toggle off, then on, and the next run gets an unset `stop`.
pr_info/steps/step_3.md:147 — high — The scheduler loop (`while not self._stopping.wait(tick_seconds): self.tick()`) and the finish path on the publish worker (step_3.md:178: `update_source(running=False); self._publish(); resolve waiters; rerun`) have no exception guard. One exception in `tick()` (for example an `OSError` from `RegistryLoader.current`'s `stat`, which only catches `ValueError`) kills the daemon loop silently, and polling stops for good. One exception in `_publish` (`load_label_catalogue`, `status_rows`, a contributor or selector) leaves `ItemState.running` set (the plan only resets `SourceState.running`) and the waiters unresolved. That source is then never polled again and `refresh()` futures hang, which breaks N-01. Fix: wrap the loop body in try/except plus log. In `_finish_source`, the cycle finish and the action finish, reset `ItemState.running` and resolve the futures in `finally`; on a publish failure, log it and keep the previous snapshot. Add a test with a raising fake contributor (or registry callable): the next tick still polls and the `refresh` future resolves.
pr_info/steps/step_1.md:76 — medium — `SettingsStore` has no lock. `update` runs on the UI and action threads while `snapshot()` / `get` run on the tick thread and the publish worker, so copying the nested dict during a mutation can raise `RuntimeError` ("dictionary changed size during iteration"). Without a guard on the loop, that error kills the scheduler (see the finding above). Fix: guard `update`, `snapshot` and `get` with a `threading.Lock`.

**Decisions**:

tasks

- pr_info/steps/step_3.md (~line 147, the scheduler loop, and ~line 178, the finish path): guard the engine threads against exceptions. Wrap the body of the scheduler loop (`self.tick()`) in try/except that logs the exception and keeps looping. In `_finish_source`, the cycle finish path and the action finish path, reset `ItemState.running` (not only `SourceState.running`) and resolve the waiting futures in a `finally` block. When `_publish` fails, log it and keep the previous snapshot. Add a test using a raising fake contributor or registry callable: after the failure, the next tick still polls the source and the pending `refresh()` future resolves.

**Changes**:

applied
applied

## Round 5 — 2026-12-06

**Findings**:

pr_info/steps/step_3.md:103 — high — `CycleRunner` still keeps one stop `Event` per cycle for its whole lifetime, and no step clears or replaces it. This was raised in rounds 3 and 4 and is still unfixed. `stop_empty` (line 106) sets the event when a launch toggle goes off. When the toggle comes back on, `start_due` (line 105) passes the same, already-set event to `make_ctx`, so every later run returns at its first checkpoint. F1 launching and F4 dispatch then stay silently dead until the hub restarts. No H1a test can catch it because H1a registers no cycles. Fix: create a fresh `Event` per run in `start_due` (or clear the old one before each run), and add a `test_engine_cycles.py` case: toggle off, then on, and the next run's `CycleContext.stop` is unset.

**Decisions**:

escalate

**Changes**:

escalate

**Escalate reason**: Unresolved high finding, raised in rounds 3–5 and never fixed: in pr_info/steps/step_3.md:103 the CycleRunner's per-cycle stop Event is never cleared or replaced. After a launch toggle goes off and back on, every later F1/F4 run stops at once, until the hub restarts. The re-litigation rule stopped me from accepting it, and the final round allows no tasks, so a human must decide whether to apply the one-line fix (a fresh Event per run in start_due, plus a test_engine_cycles.py case).
