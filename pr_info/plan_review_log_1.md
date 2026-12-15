# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_4.md:221 — medium — The plan deletes `TestFailureComment` and `TestHandleWorkflowFailure` and keeps only the diff-stat cases. After that, no create_plan-level test checks how a deliberate failure is reported: the `## ❌ Planning Failed` heading, the absence of a `Category` line, and `from_label_id="planning"`. `test_runtime.py` only uses a fake definition, and `test_guard_net` only checks the "Crashed" path. The issue requires the failure comment text to stay identical. Fix: keep one end-to-end deliberate-failure test (for example the output-validation failure) that reads the comment and the `from_label_id` keyword from the patched `_FH.handle_workflow_failure` call.
pr_info/steps/step_4.md:258 — low — The step requires the `workflow_scripts` contract to pass, but its LLM prompt only says "all checks passing". By CLAUDE.md the checks are mypy, ruff and pytest, so lint-imports may never run. Name `mcp__mcp-tools-py__run_lint_imports_check` explicitly in the step's finish instructions.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 221), keep one end-to-end create_plan deliberate-failure test instead of deleting all of TestFailureComment/TestHandleWorkflowFailure. Use the output-validation failure as the example. Patch `_FH.handle_workflow_failure` and assert on the recorded call: the comment contains the `## ❌ Planning Failed` heading, it has no `Category` line, and `from_label_id="planning"` is passed. This checks that the failure comment text stays identical, as the issue requires.
- In pr_info/steps/step_4.md (around line 258), name `mcp__mcp-tools-py__run_lint_imports_check` explicitly in the step's finish instructions and LLM prompt, and state that the `workflow_scripts` contract must pass. Today the prompt only says "all checks passing".

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_4.md:68 — low — `PLAN_CREATION_LABEL` moves to `steps.py` and is used only for the commit message. The seven `step_texts` in `definition.py` (lines 45–51) each hard-code "Plan creation" again. Today one constant drives both the step lines and the commit prefix, so the plan splits it into eight copies of the same string. Keep the constant in `definition.py`, build the step texts from it, and import it into `steps.py`.
pr_info/steps/step_4.md:199 — low — The new modules `steps.py` and `definition.py` get no mirrored test files (`tests/workflows/create_plan/test_steps.py`, `test_definition.py`), which goes against the knowledge-base rule that test structure mirrors source. The tests for `definition.failed_parts` stay in `test_failure_handling.py`, and `success_label` / `end_line` are only tested indirectly through other test files. Either put the definition cases in `test_definition.py`, or state in the plan why the existing test files stay the home for them.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 68), keep `PLAN_CREATION_LABEL` defined in `definition.py`. Build the seven `step_texts` from that constant instead of hard-coding "Plan creation", and have `steps.py` import it for the commit message. That keeps one source for the string.
- In pr_info/steps/step_4.md (around line 199), add mirrored test files `tests/workflows/create_plan/test_definition.py` and `tests/workflows/create_plan/test_steps.py`. Move the `definition.failed_parts` cases into `test_definition.py` and add direct tests there for `success_label` and `end_line`. Put the step-function tests in `test_steps.py`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
