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

### Step 1: Prompt-text changes — scope guard, supervisor-added facts, scoped follow-up rounds, robust updater
See [step_1.md](./steps/step_1.md)

- [x] Implementation: edit `issue-updater.md`, `issue-analyst.md`, `issue_analyse/SKILL.md` and `issue_analyse_supervisor/SKILL.md` per step 1
- [x] Quality checks (targeted tests, fast unit tests, mypy, ruff, "final round" search, invisible-character search) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the summary and step plan
- [ ] PR summary prepared
