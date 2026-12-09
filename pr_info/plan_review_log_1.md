# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

pr_info/steps/step_11.md:40 — medium — The containment rule allows 0.1 s of tolerance on the end side too (`q.end <= p.end + TOL`). A short phase that starts just after another one ends would then show as nested inside it. Example: `rebase` ends at 105.00 s and `formatter_config` runs from 105.02 to 105.05 s, so `formatter_config` gets depth 1 under `rebase`. Only fallback starts (end − `duration_s`) are imprecise; ends are always the end line's asctime. Fix: keep the tolerance on the start side only, and add a test where a phase starts within 0.1 s after another ends and must not nest.
pr_info/steps/step_11.md:47 — low — The new `main()` wiring has no test: the pipeline-time rows, the "unexplained" rows from `uncovered(...)`, the no-phase-lines fallback message and the summary sum. Fix: move the row and total assembly into a pure function that takes `phases`, `llm`, build start/end and `min_gap`, and test it with one case.
pr_info/steps/step_8.md:25 — low — create-pr and create-plan wrap their workflow phases as decorators, so a failing return value logs `status=ok`. Examples: `check_prerequisites` → False, `create_pull_request` → `(None, err)`, `manage_branch` → None. Implement's `prerequisites` uses `phase.fail()` and logs `error` for the same kind of failure. The issue allows the decorator form, but this difference is not documented. Fix: state it in the summary's status rules and in the README "Phase lines" section (step 11), or use `fail()` where the core.py line budget allows.
pr_info/steps/step_6.md:15 — low — If `review/core.py` ends up above 750 lines, the plan writes `pr_info/.blocked.txt` and stops. The issue names a fallback instead: extract the review round body into a new module. Measured risk is small: only 2 lines in the file are ≥85 characters, so the extra indent should wrap few lines. Fix: replace the stop with that extraction fallback.

**Decisions**:

tasks

- In pr_info/steps/step_11.md (~line 40), change the containment rule so the 0.1 s tolerance applies only to the start side (q.start >= p.start - TOL) and the end check is exact (q.end <= p.end). Add a test case where a phase starts within 0.1 s after another phase ends (e.g. rebase ends 105.00 s, formatter_config runs 105.02–105.05 s) and must stay at depth 0, not nest.
- In pr_info/steps/step_11.md (~line 47), move the row and total assembly from main() into a pure function that takes phases, llm, build start/end and min_gap. Add one test for it that covers the pipeline-time rows, the 'unexplained' rows from uncovered(...), the no-phase-lines fallback message and the summary sum.
- In pr_info/steps/step_8.md (~line 25) and the step 11 README 'Phase lines' section, state that create-pr and create-plan phases are wrapped with the decorator form, so a failing return value (False, (None, err), None) still logs status=ok. Implement's prerequisites phase uses phase.fail() and logs error. Also add this difference to the status rules in the summary.
- In pr_info/steps/step_6.md (~line 15), drop the 'write pr_info/.blocked.txt and stop' fallback for review/core.py going over 750 lines. Use the fallback the issue names instead: extract the review round body into a new module.

**Changes**:

applied
applied
applied
applied
applied
