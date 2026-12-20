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

## Round 2 — 2026-12-20

**Findings**:

`pr_info/steps/step_1.md:42` — medium — `_run_reviewer` is shared by both lanes: `REVIEW_PLAN` and `REVIEW_IMPLEMENTATION` (`config.py:98,127`). The new resume-prompt clause ("run the checks the Fixes section of the review prompt asks for (its check instructions and the tests of the code you changed)") would therefore also go to the plan reviewer. That reviewer only edits `pr_info/steps/*.md`, and its Fixes section asks for no checks, so the clause invites pointless check and test runs in plan review. Either add the clause only for the implementation lane, or word it conditionally (e.g. "if any"). Add a test that the plan lane's resume prompt is unchanged.
`pr_info/steps/step_1.md:58` — medium — The shared override says "even if the instructions above ask for it". In the CI Fix prompt, step 3 ("all checks the project's rules ask for per change") points to the project rules, and the issue's Problem row says `.claude/CLAUDE.md` asks for the full unit suite. Those rules sit in the session context, not "above". The CI Fix prompt's final Rules line, "Ensure all quality checks pass before finishing", also comes after the override. The LLM may still run the full suite. Make the sentence cover the project's rules too, e.g. "even if the project's rules or the instructions above ask for it", and update the pinned `_NO_FULL_SUITE` constant.
`pr_info/steps/step_1.md:82` — low — A command-toolkit repo's CI-fix session gets `implement_final` grants: exact argv, no extra arguments. Its only test command is therefore the whole `test@quick` suite. The new sentence ("re-run the failing checks … the tests of the code you changed. Do not run the full test suite") then contradicts the only test command it can run. Name this known limit next to the decision-4 note in `toolkits.md`.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 42), word the resume-prompt clause in _run_reviewer conditionally, because it is shared by the REVIEW_PLAN and REVIEW_IMPLEMENTATION lanes. For example: 'run the checks the Fixes section of the review prompt asks for, if any (its check instructions and the tests of the code you changed)'. This keeps it harmless for the plan reviewer. Update the planned test that pins the clause to match.
- In pr_info/steps/step_1.md (around line 58), change the shared override sentence so it also overrides the project's rules, e.g. 'even if the project's rules or the instructions above ask for it'. The CI Fix prompt points to rules in .claude/CLAUDE.md that sit in the session context, not above the override. Update the pinned _NO_FULL_SUITE constant and its test to the new wording.
- In pr_info/steps/step_1.md (around line 82), add a sentence to the planned toolkits.md text next to the decision-4 note. It must name the known limit: a command-toolkit repo's CI-fix session gets the exact-argv implement_final grants, so its only test command is the full test@quick suite, and the 'do not run the full test suite' instruction cannot be followed there.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-20

**Findings**:

`pr_info/steps/step_2.md:98` — high — Three existing tests fail once `DEFAULT_BINDINGS["rebase"]` becomes `test@unattended`, and the plan names none of them. The catch-all only covers tests "pinned to `test@standard`" and only the rebase, verify and toolkit modules. (1) `tests/utils/test_prompt_slots.py:298` `TestRebaseScope` asserts the rebase grants list `` `npm test` `` and not `npm run test:ci`; both expectations must flip. (2) `tests/workflow_steps/rebase/test_command_toolkit_binding.py:79` `test_run_all_checks_reports_keys_and_fix_texts`: `_CONFIG` declares no `test.unattended`, and `resolve_depth` has no fallback for that depth, so `_run_all_checks` raises `CheckRunError`; add `test.unattended` to the config. (3) `tests/workflow_steps/rebase/test_prompt.py:174` `test_rendered_prompt_command_toolkit_claude`: `_COMMAND_CONFIG` has only `test.standard`, so `npm test` is no longer granted at entry `rebase`; add a `test.unattended` line and update the expectation. List all three in the step and in the `summary.md` Files table.
`pr_info/steps/step_1.md:132` — medium — The plan says "Existing tests stay green", but `tests/workflows/review/test_reviewer.py:619` asserts `"After the edits, begin your final message"`. The new resume text puts the checks clause between "After the edits," and "begin your final message", so this assertion fails. Update it in this step.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 98) and in the summary.md Files table, list the three existing tests that break when DEFAULT_BINDINGS["rebase"] becomes test@unattended, and give the fix for each. (1) tests/utils/test_prompt_slots.py:298 TestRebaseScope: flip the expectations so the rebase grants list `npm run test:ci` and not `npm test`. (2) tests/workflow_steps/rebase/test_command_toolkit_binding.py:79 test_run_all_checks_reports_keys_and_fix_texts: add a test.unattended entry to _CONFIG so resolve_depth does not raise CheckRunError. (3) tests/workflow_steps/rebase/test_prompt.py:174 test_rendered_prompt_command_toolkit_claude: add a test.unattended line to _COMMAND_CONFIG and update the expected granted test command.
- In pr_info/steps/step_1.md (around line 132), replace 'Existing tests stay green' with a task to update the assertion at tests/workflows/review/test_reviewer.py:619. It checks for 'After the edits, begin your final message', and the new checks clause now sits between those words, so the assertion must match the new resume text.

**Changes**:

applied
applied
applied

## Round 4 — 2026-12-20

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
