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

### Step 1: `check_and_fix_ci(max_fix_attempts=...)` — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code): `TestMaxFixAttempts` in `tests/workflow_steps/test_ci_fix_loop.py`; `max_fix_attempts` keyword in `check_and_fix_ci` (loop bound, log lines, comment, docstring)
- [x] Quality checks (format, pylint, mypy, pytest, ruff) — fix all issues
- [x] Commit message prepared

### Step 2: CLI `--fix N` = N fix attempts, single `check_and_fix_ci` call — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): `_run_auto_fixes` reduced to one call, `execute_check_branch_status` call site, `_validate_fix` + `--fix` parser argument, `docs/cli-reference.md` bullet, test updates in auto_fixes / check_branch_status / parsers / cli_integration tests
- [ ] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared (include intended behaviour changes from `summary.md`)
