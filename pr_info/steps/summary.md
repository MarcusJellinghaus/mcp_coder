# Summary — #1944: Plans name the tests of each step

Part of #1945 (test-tiers epic, phase 3).

## Goal

The plan author knows best which slow or integration tests a step touches. This change makes every plan step name its tests (**TESTS**), makes plan review check that item, and makes the implement step read and run it.

## Architectural / design changes

The changes are to prompt text, skill prose and one doc. No Python logic changes. TESTS is free text in the step file and no code parses it (only `create_plan/prerequisites.py` and `task_tracker_prep.py` check that step files exist).

| Stage | Before | After |
|---|---|---|
| Plan creation (`prompts.md` › Implementation Plan Creation, `implementation_new_tasks` skill) | Steps specify WHERE/WHAT/HOW/ALGORITHM/DATA | Steps also specify **TESTS**: the test files to write or change, the slow or integration tests the step exercises (file or test group, "none" allowed), and external-service tests only when the step is about that service |
| Plan review (`prompts.md` › Review Plan Reviewer, `plan_review` skill) | Checks the test coverage strategy | Also checks that each step has TESTS and that they match the step. In the headless review, a missing or mismatched TESTS item is a `high` finding |
| Implementation (`prompts.md` › Implementation Prompt Template) | "Read linked files in `pr_info/steps/` if referenced"; the LLM guesses the slow tests to run (#1677 wording) | Always reads `pr_info/steps/step_N.md` for the tracker's current `### Step N` and runs its TESTS while working. One paragraph after `[check_instructions]` makes TESTS decide which slow or integration tests run, overriding the instructions above but not the project's rules. A TESTS entry the session cannot run is skipped (not a block, no `.blocked.txt`). Steps without TESTS keep the #1677 wording |

Design rules:
- Language-neutral wording, with no tool names. The toolkit decides how tests run.
- Tests pin only this issue's sentences, never mcp-tools-py's `[check_instructions]` fragment text.
- The skip clause writes `.blocked.txt` without the `pr_info/` prefix, so the RULES blocked bullet stays the first bullet that names `pr_info/.blocked.txt` (`test_blocked_file_is_the_only_report_channel`).
- `prompts.md` has 701 lines and CI's limit is 750, so additions stay at a few lines.
- The `implement_final` gate stays unit-only (`test@quick`).

## Files modified

```
src/mcp_coder/prompts/prompts.md                          # plan, plan-reviewer and implement prompts
.claude/skills/implementation_new_tasks/SKILL.md          # TESTS item in its step list
.claude/skills/plan_review/SKILL.md                       # "Focus on" line for TESTS
docs/processes-prompts/processes/05-implementation.md     # implement-step test wording
tests/prompts/test_workflow_prompt_text.py                # new constants + parametrized test; _IMPLEMENT_FULL_SUITE_SCOPE
```

No files are created or deleted, apart from these plan files.

## Steps

1. Plan side: plans name TESTS, and plan review checks them.
2. Implement side: the implement prompt reads and runs the step's TESTS, and the doc says so.
