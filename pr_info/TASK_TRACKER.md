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

### Step 1: Split `test_core.py` into helper module, failures and severity-floor tests
See [step_1.md](./steps/step_1.md)

- [x] Implementation: create `plan_lane_helpers.py`, `test_core_failures.py`, `test_core_severity_floor.py`; trim `test_core.py` (collect-only count unchanged)
- [x] Quality checks: format, mypy, ruff, targeted pytest, file size, empty diff on `core.py`/`conftest.py` — fix all issues
- [x] Commit message prepared

### Step 2: Move PR-feedback tests out of `test_core_after_steps.py`
See [step_2.md](./steps/step_2.md)

- [x] Implementation: create `test_core_pr_feedback.py`; move `test_rebase_slot_has_no_stale_follow_up_markers` to `test_steps.py`; trim `test_core_after_steps.py` (collect-only count unchanged)
- [x] Quality checks: format, mypy, ruff, targeted + full unit pytest, pylint, vulture, lint-imports, tach, file size, empty diff vs main on `core.py`/`conftest.py` — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch (pure move only)
- [ ] PR summary prepared, including the `core.py` 737-line exception note from `summary.md`
