# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

pr_info/steps/step_9.md:76 — high — The stale deadline is computed once per full build over all global facts, and that includes the `cpu` fact itself (interval 3 s, `sources/cpu.py:36`). So every full build gets a deadline of about cpu `fetched_at` + 9 s, and later cpu polls cannot move it forward. The result is a forced full build roughly every 9 s instead of only at the 30 s floor or a real deadline. This contradicts the "equivalent" claim under "Agreed simplifications" in summary.md. Fix: leave `FOOTER_ONLY_SOURCES` producers out of `full_build`'s `next_stale_at` input, because the per-publish `current_stale_globals` comparison already catches their staleness. Alternatively, recompute the deadline at each footer-only publish, as the issue says.
pr_info/steps/step_9.md:106 — high — No engine test covers several successive cpu polls that span more than 3 × the cpu interval but less than 30 s. Such a test should assert every publish stays footer-only (`groups is` the previous groups). Without it the deadline regression above passes every listed test.
pr_info/steps/step_9.md:77 — medium — `tick()` now uses the tick-key comparison in place of the existing `resumed` publish submit. The step tests only the registry change (`step_9.md:109`). It needs tests that an interval change and a pause ending each submit a full publish. Today's resume-publish behaviour would otherwise be replaced without a test.
pr_info/steps/step_2.md:61 — low — `_filter_lookups` sketches `lambda row: row.render[cid]...` per column id. Built in a dict comprehension, every lambda binds the last `cid` (late binding). Specify `functools.partial` or a default argument, and add a test with two filtered columns.
pr_info/steps/step_7.md:33 — low — The ALGORITHM reads `self._level`, but WHAT (`step_7.md:14`) declares only `_count` and `_icon_state`. Add `_level`, or take the level from `_icon_state`.
pr_info/steps/step_12.md:5 — low — The prompt allows production code "if a bound fails", but the Tests section says to write `pr_info/.blocked.txt` and stop when a bound fails. Keep one instruction.

**Decisions**:

tasks

- pr_info/steps/step_9.md:76 — Change the full_build stale-deadline computation so FOOTER_ONLY_SOURCES producers (e.g. cpu) are left out of the next_stale_at input; their staleness is already caught by the per-publish current_stale_globals comparison. State this explicitly in the ALGORITHM, and adjust the 'equivalent' claim under 'Agreed simplifications' in pr_info/steps/summary.md if it needs it.
- pr_info/steps/step_9.md:106 — Add an engine test to the Tests section: run several successive cpu polls that together span more than 3 × the cpu interval but less than the 30 s floor, and assert every publish is footer-only (the new snapshot's groups `is` the previous groups).
- pr_info/steps/step_9.md:77/109 — Add tests to step 9 showing that tick() still submits a full publish (1) when a source interval changes and (2) when a pause ends (resume). This keeps today's resume-publish behaviour covered now that the tick-key comparison replaces it.
- pr_info/steps/step_2.md:61 — In the _filter_lookups sketch, bind the column id per lambda with functools.partial or a default argument (e.g. `lambda row, cid=cid: ...`) so each one doesn't late-bind the last cid. Add a test with two filtered columns that checks each one filters on its own column.
- pr_info/steps/step_7.md:14/33 — Make WHAT and ALGORITHM agree: add `_level` to the declared state in WHAT, or change the ALGORITHM to take the level from `_icon_state`.
- pr_info/steps/step_12.md:5 — Fix the contradiction about failing bounds: keep the instruction to write pr_info/.blocked.txt and stop when a bound fails, and delete the prompt text that allows production code changes in that case.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

pr_info/steps/step_9.md:76 — medium — `publish.full_build` has to leave out `FOOTER_ONLY_SOURCES` producers, but step 9 (line 52) defines that constant in `engine_sources.py`. `publish.py` would then import the source-scheduling module. That flips the dependency direction: today nothing in `publish` imports `engine_*`. Define the set in `publish.py` or `staleness.py` and import it into `engine_sources.py`, or pass it to `full_build` as a parameter.
pr_info/steps/step_11.md:41 — medium — The issue says the quit-time `stop_all` join stall "will show" in the stall logger, but this design cannot log it. `on_quit` runs from `aboutToQuit`, after the event loop has exited, so the heartbeat never fires again. `engine.stop()` has also already detached and closed the hub.log and log-dock handlers by then. Either state this limitation in the plan and the docs (U7 row in step 1), or have `StallWatch.stop()` log a stall that is still in progress, ordered so the handlers are still attached.
pr_info/steps/step_12.md:37 — low — `_rebuilt` uses `replace(r, next_action="changed")`, which copies the old `render`. The changed rows then show stale text and sort keys, unlike what `build_snapshot` produces, so the scale test measures an unrealistic follow-up. Re-render the changed rows with `render_row(..., COLUMNS)`.

**Decisions**:

tasks

- pr_info/steps/step_9.md:52/76 — Move FOOTER_ONLY_SOURCES out of engine_sources.py into publish.py (or staleness.py) and import it into engine_sources.py, so publish never imports an engine_* module. Update the WHERE/WHAT sections to match.
- pr_info/steps/step_11.md:41 — Make the quit-time stop_all join stall show up in the logs. Have StallWatch.stop() log a stall that is still in progress, and order on_quit so this happens before engine.stop() detaches the hub.log and log-dock handlers. Add a test for it. If that ordering can't be done, state the limitation in step 11 and in the U7 row of step 1 instead.
- pr_info/steps/step_12.md:37 — In _rebuilt, re-render changed rows with render_row(..., COLUMNS) instead of replace(r, next_action="changed") on the old render, so the scale test's follow-up snapshot matches what build_snapshot produces.

**Changes**:

applied
applied
not applied: ordering can't be done without changing engine.stop(). The quit stall happens inside engine.stop() (stop_all join), and the same call then detaches the hub.log and log-dock handlers. Logging it would need a hook inside engine.stop(), which is out of scope. The limitation is now stated in step_11.md (HOW) and in the U7 row of step_1.md, as the task's fallback allows.
applied

## Round 3 — 2026-12-09

**Findings**:

pr_info/steps/step_3.md:31 — high — Contradiction between steps 2 and 3 on test rows with an inline action. From step 3, the finisher always sets `inline_action=None` when it gets no `actions`/`snapshot`. `make_row` passes every row through `render_row(row, columns)` (step_2.md:71), and the natural way to write `render_row` is through `make_finisher(columns)`. So `make_row(..., inline_action="<id>")`, which step 3 relies on for `test_delegate.py`, `test_window_actions.py`, `test_work_groups.py` and `test_merge_ui.py`, would silently get `inline_action=None` back, and those inline-button tests fail. Step 12's `_rebuilt` (which calls `render_row`) has the same problem. Fix: make the finisher, or at least `render_row`, keep the row's existing `inline_action` when no `actions` are given, and change the step-3 `test_render.py` case "`None` without actions" to "unchanged without actions".

**Decisions**:

tasks

- pr_info/steps/step_3.md:31 — Change the finisher (or at least render_row) so it keeps the row's existing inline_action when no actions/snapshot are given, instead of forcing it to None. Rewrite the step-3 test_render.py case '`None` without actions' as 'unchanged without actions'. Check that make_row(..., inline_action=...) in step 2 (step_2.md:71) and _rebuilt in step 12 keep the inline_action they were given.

**Changes**:

applied
applied

## Round 4 — 2026-12-09

**Findings**:

pr_info/steps/step_6.md:38 — high — The ALGORITHM line `structural = remove | any(sync children) | insert`, written the obvious way as `any(self._sync_children(g, …) for g in self._groups)`, short-circuits. After the first group that returns True, the remaining groups' `_sync_children` never runs. `_store_values` then does `fresh[old.key]` on a child that is still stored but was removed from the snapshot, and raises KeyError; any added children of those groups are dropped. This happens whenever one snapshot adds or removes children in two or more groups. Fix: say explicitly that `_sync_children` runs for every group before combining the results (e.g. build a list first, then `any(list)`). Add a test to `tests/hub/ui/test_tree_model_apply.py` that adds and removes children in two groups in the same snapshot.

**Decisions**:

tasks

- pr_info/steps/step_6.md:38 — Change the ALGORITHM so _sync_children runs for every group before the results are combined (e.g. `changed = [self._sync_children(g, ...) for g in self._groups]; structural = removed or any(changed) or inserted`), and state that a short-circuiting any() over a generator is not allowed here. Add a test to tests/hub/ui/test_tree_model_apply.py that adds and removes children in two groups in one snapshot and asserts both groups end up matching the snapshot with no KeyError.

**Changes**:

applied
applied

## Round 5 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
