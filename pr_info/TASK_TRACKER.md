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

### Step 1: Producer side — analyst report, updater report, analysis check list ([step_1.md](./steps/step_1.md))

- [ ] Implementation: edit `issue-analyst.md` Report section, `issue-updater.md` Report bullet, `issue_analyse/SKILL.md` Focus on list (no new tests; deploy tests are the guard)
- [ ] Quality checks: deploy-neutral/path tests, fast unit suite, mypy, ruff, format — fix all issues
- [ ] Commit message prepared

### Step 2: Consumer side — supervisor skill ([step_2.md](./steps/step_2.md))

- [ ] Implementation: apply edits 0–8 to `issue_analyse_supervisor/SKILL.md` (no new tests; deploy tests are the guard)
- [ ] Quality checks: deploy-neutral/path tests, fast unit suite, mypy, ruff, format — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary and step files
- [ ] PR summary prepared
