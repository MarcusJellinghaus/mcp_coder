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

### Step 1: Reorganise the create_pr tests to mirror the coming modules — [step_1.md](./steps/step_1.md)

- [ ] Implementation: rename `test_file_operations.py` → `test_cleanup.py` and `test_generation.py` → `test_summary.py`, move `TestCleanupRepository` into `test_cleanup.py`, fix imports (test count unchanged)
- [ ] Quality checks — fix all issues (pytest targeted, mypy, ruff, file size, compact diff)
- [ ] Commit message prepared

### Step 2: Move the step functions out of `create_pr/core.py` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: move functions into `cleanup.py`, `summary.py`, `prerequisites.py`; update `core.py` imports/docstring; retarget test imports and patch strings; update docs line numbers
- [ ] Quality checks — fix all issues (pytest targeted + git_integration + full unit suite, mypy, ruff, pylint, vulture, lint-imports, tach, file size, compact diff)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
