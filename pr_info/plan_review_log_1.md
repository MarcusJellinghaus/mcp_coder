# review-plan review log 1

## Round 1 — 2026-12-20

**Findings**:

`pr_info/steps/step_2.md:16` — medium — The docs list leaves out `docs/architecture/toolkit-interface.md:106-108`, which says `check_instructions.unattended` fills the regression-fix test-filter line "in automated rebases only". Once `_marker_filter_text` is keyed on the entry's binding (decision 6), that sentence is wrong for the manual `rebase` entry. Add it to the step's Docs section.
`pr_info/steps/step_2.md:18` — low — The plan says `engine.py` does not change, but the `run_llm_rebase` docstring (`src/mcp_coder/workflow_steps/rebase/engine.py:652-655`) says `automated` "adds the toolkit's unattended test-filter instruction to the regression-fix prompt". With the default bindings that becomes false: the manual rebase gets the same filter. Update the docstring in this step.
`pr_info/steps/step_1.md:40` — medium — The new check instruction lives only in the fresh-review Fixes text. The task branch (`tasks is not None`) stays unchanged, and its resume prompt (`reviewer.py:302-308`) says "After the edits, begin your final message with one line per task… Then re-emit your structured report". That most recent instruction does not mention the checks and reads as "report right after editing", so the reviewer may skip `[check_instructions]` and the changed-code tests. Add a short clause to the resume prompt such as "run the checks the Fixes section asks for", with a test pinning it, or say explicitly why the session context is enough.

**Decisions**:

tasks

- In pr_info/steps/step_2.md Docs section (around line 16), add docs/architecture/toolkit-interface.md:106-108 and update its sentence saying check_instructions.unattended fills the regression-fix test-filter line 'in automated rebases only' so it matches the binding-keyed _marker_filter_text (decision 6), including the manual rebase entry.
- In pr_info/steps/step_2.md (around line 18), replace the claim that engine.py does not change: add a task to update the run_llm_rebase docstring (src/mcp_coder/workflow_steps/rebase/engine.py:652-655). It must no longer say `automated` alone adds the unattended test-filter instruction, because with the default bindings the manual rebase gets the same filter.
- In pr_info/steps/step_1.md (around line 40), extend the plan to the task branch (tasks is not None): add a short clause to the resume prompt in reviewer.py:302-308 telling the reviewer to run the checks the Fixes section asks for ([check_instructions] and the changed-code tests) before reporting, and add a test that pins this clause in the resume prompt.

**Changes**:

applied
applied
applied
applied
