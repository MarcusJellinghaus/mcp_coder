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

### Step 1: `/epic_run` skill — lanes, work picker, held set, branch / merge / hand-off rules ([step_1.md](./steps/step_1.md))

- [x] Implementation: add `test_epic_run_grants` and update the `test_epic_run_is_user_only` docstring in `tests/icoder/test_repo_skills.py`; rewrite `.claude/skills/epic_run/SKILL.md` and `.claude/skills/epic_run/watch_list_mode.md`
- [x] Quality checks (pytest, pylint, mypy, file size, self-check search) — fix all issues
- [x] Commit message prepared

### Step 2: Docs — `/epic_run` descriptions and permission inventory ([step_2.md](./steps/step_2.md))

- [ ] Implementation: update `claude_cheat_sheet.md`, `development-process.md`, `10-pr-merge.md`, `claude-code.md` and `tool-inventory.md`
- [ ] Quality checks (pytest, pylint, mypy, stale-wording search) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
