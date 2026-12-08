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

### Step 1: Parser `count_tasks` / `TaskCount` + `CHECKBOX_PATTERN` in the shim
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports, format) — fix all issues
- [x] Commit message prepared

### Step 2: `TasksContributor`, `TASKS` cell and memo; register contributor
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports, format) — fix all issues
- [x] Commit message prepared

### Step 3: Tasks column (`TASKS_COLUMN`); register column
See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports, format) — fix all issues
- [x] Commit message prepared

### Step 4: `hub_ui_integration` test for the Tasks column + doc fixes
See [step_4.md](./steps/step_4.md)

- [x] Implementation (UI integration test + doc updates)
- [x] Quality checks (pylint, pytest, mypy, format) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
