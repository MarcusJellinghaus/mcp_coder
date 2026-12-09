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

### Step 1: Delete an empty crash log at interpreter exit — [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): `_cleanup()`, atexit registration, `_reset_for_testing()`, docstrings in `crash_logging.py`; new cleanup tests in `tests/utils/test_crash_logging.py`
- [ ] Quality checks (pytest, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 2: Mock `enable_crash_logging` in CLI command unit tests — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): autouse `_mock_enable_crash_logging` fixture in `tests/cli/commands/conftest.py`; whitelist entry in `vulture_whitelist.py`
- [ ] Quality checks (pytest, mypy, ruff, vulture, full unit suite) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
