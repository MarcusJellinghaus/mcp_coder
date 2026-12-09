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
