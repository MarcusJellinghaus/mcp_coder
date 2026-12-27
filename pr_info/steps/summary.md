# Summary — #1532 Plans: keep steps to what the implement run may do

## Problem

Plans sometimes contain step tasks the headless `implement` run is not allowed to do: commit/push and wait for CI, run a shell script, change dependencies. The run then stops as blocked and the step's finished work stays uncommitted. `planning_principles.md` and the prompts ban manual tests, "verify everything" steps, check-tool lists and tracker edits, but not these cases. So neither plan creation nor plan review catches them.

## Design

Text-only change. No Python source changes.

- **One source of truth:** a new section "What a step may do" in `.claude/knowledge_base/planning_principles.md` holds the full lists: what a step must not ask for, what it may do, and where the other work goes.
- **Prompts carry one short rule sentence** that names the forbidden groups and points to the section "if present", because target repos may not have the file or an updated copy. The sentence is identical in "Implementation Plan Creation" and "Review Plan Reviewer" and pinned by one test constant. "Review Plan Reviewer" also says a violation is a `high` finding. "Initial Analysis" gets a one-line early reminder.
- **Skills only point to the section:** `plan_review`, `plan_review_supervisor`, `plan_update`, `implementation_new_tasks`. The two review skills have no severity scale, so there a violation is "flagged as blocking the run".
- **Docs:** one linked sentence in each plan process doc; `claude-code.md` lists the wider set of users of `planning_principles.md`.
- **Not changed:** the implement prompt, `plan-engineer.md` (it preloads `plan_review` and `plan_update`). No automatic check for forbidden command words.

## Constraints that shape the wording

- Deployed `.claude/` prose must not name Python tools or conventions (`tests/cli/commands/test_init_deployed_neutral.py`): write "dependency manifest or lockfile", never the Python file names.
- The plan-creation prompt must not contain the `[check_instructions]` placeholder (it is substituted even mid-sentence) and must stay free of Python tool names (`test_slotted_prompt_is_language_neutral`).
- The phrase "stop and report" must not appear in the new prompt text (`tests/workflows/implement/test_task_processing_blocked.py`).
- `src/mcp_coder/prompts/prompts.md` is 706 lines, limit 750: additions stay at about four lines.
- The pinned rule sentence sits on one line in both prompts, so the substring check holds.

## Files to modify

| File | Step |
|---|---|
| `.claude/knowledge_base/planning_principles.md` | 1 |
| `.claude/skills/plan_review/SKILL.md` | 1 |
| `.claude/skills/plan_review_supervisor/SKILL.md` | 1 |
| `.claude/skills/plan_update/SKILL.md` | 1 |
| `.claude/skills/implementation_new_tasks/SKILL.md` | 1 |
| `docs/processes-prompts/processes/02-plan-creation.md` | 1 |
| `docs/processes-prompts/processes/04-plan-review.md` | 1 |
| `docs/processes-prompts/processes/14-automated-plan-review.md` | 1 |
| `docs/repository-setup/claude-code.md` | 1 |
| `tests/prompts/test_workflow_prompt_text.py` | 2 |
| `src/mcp_coder/prompts/prompts.md` | 2 |

No files are created or deleted.

## Steps

1. Knowledge-base section, skill pointers, doc sentences.
2. Prompt rule sentence (test first), `high` severity, early reminder.

## Open items for the owner

- After merge: look at one real plan and its review. The steps should follow the rule, and a step that breaks it should get a `high` finding.
- Close #1217 by hand after this merges (it is folded in here).
