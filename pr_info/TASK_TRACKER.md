# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Move the full-suite-once rule from CLAUDE.md into the implementation prompt

See [step_1.md](./steps/step_1.md)

- [ ] Implementation: add `_IMPLEMENT_FULL_SUITE_ONCE` + test in `tests/prompts/test_workflow_prompt_text.py` (see it fail), add bullet to `src/mcp_coder/prompts/prompts.md`, trim Pytest paragraph in `.claude/CLAUDE.md`, reword bullet in `docs/processes-prompts/processes/05-implementation.md`
- [ ] Quality checks (mypy, ruff, targeted pytest, full unit suite once, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the plan in `pr_info/steps/`
- [ ] PR summary prepared
