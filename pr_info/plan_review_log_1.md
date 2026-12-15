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
