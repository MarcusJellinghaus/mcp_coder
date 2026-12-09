# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_1.md:86` — medium — The leftover checks `search_files(pattern=r"define_labels\.LabelsManager")` and the `define_labels import logger` check on line 87 have no `glob`. They also match the plan files (`pr_info/steps/summary.md`, `step_1.md`, `step_2.md`), so the expected result "no match" can never happen. Scope both to `glob="src/**/*.py"` and `glob="tests/**/*.py"`.
`pr_info/steps/step_2.md:116` — medium — Same problem: the `from mcp_coder\.cli\.commands\.define_labels import logger` check has no `glob`, matches the plan files, and so can never return "no match". Scope it to `src/**/*.py` and `tests/**/*.py`.
`pr_info/steps/step_1.md:34` — low — The baseline only runs `--collect-only`, yet it says "If they do not all pass in a normal run … stop" without ever running the tests. Either add the normal run of the two files or drop that condition.
`pr_info/steps/step_1.md:100` — low — Step 1 runs only the `test_define_labels*` files and never the full unit suite. `.claude/CLAUDE.md` asks for one full unit run before each implement step is completed. Add one full unit run to the step 1 checks.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around lines 86-87), add glob scoping to both leftover checks — `search_files(pattern=r"define_labels\.LabelsManager")` and the `define_labels import logger` check. Run each one twice, once with glob="src/**/*.py" and once with glob="tests/**/*.py". Without the glob, the patterns also match the plan files under pr_info/, so the expected 'no match' result can never occur.
- In pr_info/steps/step_2.md (around line 116), scope the `from mcp_coder\.cli\.commands\.define_labels import logger` check the same way: one search with glob="src/**/*.py" and one with glob="tests/**/*.py". That way it cannot match the plan files.
- In pr_info/steps/step_1.md (around line 34), make the baseline match its stop condition: add a normal pytest run of the two test_define_labels* files, with the unit-marker filter, next to the --collect-only run. Without it, the 'if they do not all pass … stop' check is never actually exercised.
- In pr_info/steps/step_1.md's checks section (around line 100), add one full unit-suite pytest run with the standard unit-marker filter from .claude/CLAUDE.md before the step is completed. This is in addition to the targeted test_define_labels* runs.

**Changes**:

applied
applied
applied
applied
applied
