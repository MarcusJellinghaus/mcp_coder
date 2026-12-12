# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

pr_info/steps/summary.md:60 — medium — The before/after collect-only counts are fixed numbers taken at e6109646, but the issue says hub files change daily. Each step's precondition only checks that the anchors exist. If a test is added inside a moved range, the hard-coded after-counts (`step_1.md:60`, `step_2.md:70`, `step_3.md:55`, `step_4.md:73`) will no longer match, and the implementer may block or tamper with the move to make them match. Each step should first record the original file's collect-only count on the current branch, then check that the new per-file counts add up to that measured number. The current figures should serve only as a guide.

pr_info/steps/step_4.md:87 — low — The issue's acceptance criteria require pylint, vulture, lint-imports and tach to pass. The plan only says "run the project's checks", which under CLAUDE.md covers mypy, ruff and pytest only. The final check for the whole PR should name these four tools explicitly, since the issue asks for them.

**Decisions**:

tasks

- In pr_info/steps/summary.md (around line 60) and in step_1.md:60, step_2.md:70, step_3.md:55 and step_4.md:73, keep the hard-coded collect-only counts but label them as reference values taken at e6109646. Add a precondition to each step: run `--collect-only` on the original file on the current branch and record that count. Then change the post-move check to: the per-file counts of the split files must add up to that recorded number. Also state that a mismatch with the reference figures is expected when tests were added upstream, and that the moved code must never be changed to make the numbers match.
- In pr_info/steps/step_4.md (around line 87), replace "run the project's checks" with an explicit final check list for the whole PR: pylint (run_pylint_check), vulture (run_vulture_check), lint-imports (run_lint_imports_check) and tach (run_tach_check), plus mypy, ruff and the full unit pytest suite. Note that the issue's acceptance criteria require all of these to pass.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
