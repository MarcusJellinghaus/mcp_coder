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

### Step 1: `/epic_run` list mode in `SKILL.md` and the docs — [step_1.md](./steps/step_1.md)

- [ ] Implementation: edits E1–E11 in `.claude/skills/epic_run/SKILL.md` and D1–D3 in the three docs (no new tests; Markdown only)
- [ ] Quality checks: targeted pytest (`test_init_deployed_neutral.py`, `test_init_deployed_paths.py`, `test_repo_skills.py`), mypy, ruff, full unit suite — fix all issues
- [ ] Commit message prepared: `docs(epic_run): accept a list of issues (--issues)`

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
