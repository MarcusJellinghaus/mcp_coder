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

### Step 1: `unowned` contributor — yellow row for an unassigned human step
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Show unassigned never hides a red-or-higher row (requires #1721 merged + rebase)
See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (mypy, ruff, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the complete branch diff and address findings
- [ ] PR summary prepared
