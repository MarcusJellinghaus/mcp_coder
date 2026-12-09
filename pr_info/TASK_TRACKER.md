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

### Step 1: Move label sync to `define_labels_sync.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation: record baseline test count, move sync symbols to `define_labels_sync.py`, fix up imports/logger/docstring, rename and retarget the two test files, update `LabelsManager` patch targets and docstring name
- [x] Quality checks — fix all issues (format, mypy, ruff, pytest targeted + full unit suite, lint-imports, tach, vulture, file size, leftover check, compact diff)
- [x] Commit message prepared

### Step 2: Move issue validation to `define_labels_validation.py`, update docs rows — [step_2.md](./steps/step_2.md)

- [x] Implementation: record baseline test count, move validation symbols to `define_labels_validation.py`, fix up imports/logger/docstring, rename and retarget the three test files, update `test_define_labels_format.py` import, update the five docs references
- [x] Quality checks — fix all issues (format, mypy, ruff, pytest full unit suite, pylint, vulture, lint-imports, tach, file size, leftover check, compact diff)
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review full diff against base branch (pure move, no logic change)
- [ ] PR summary prepared
