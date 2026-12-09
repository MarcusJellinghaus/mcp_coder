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

### Step 1: Move `_format_failure_keys` to `rebase_checks.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation: move `TestFormatFailureKeys` to `test_checks.py`; move `_format_failure_keys` to `rebase_checks.py` via `move_symbol` and fix up imports
- [x] Quality checks (format, ruff, mypy, pytest unit + `git_integration` on `tests/workflows/rebase`) — fix all issues
- [x] Commit message prepared

### Step 2: Move pre-rebase guards to `rebase_guards.py` — [step_2.md](./steps/step_2.md)

- [x] Implementation: switch `test_guards.py` to `rebase_guards`, retarget `test_workflow.py` patches, update `conftest.py` imports; move guards via `move_symbol` and fix up
- [x] Quality checks (format, ruff, mypy, pytest unit + `git_integration` on `tests/workflows/rebase`) — fix all issues
- [x] Commit message prepared

### Step 3: Move conflict scan + conflict prompt to `rebase_conflicts.py` — [step_3.md](./steps/step_3.md)

- [ ] Implementation: move conflict-repo helpers to `conftest.py`, create `test_conflicts.py`, trim `test_git_helpers.py` / `test_llm_steps.py`; move conflict symbols via `move_symbol` and fix up
- [ ] Quality checks (format, ruff, mypy, pytest unit + `git_integration` on `tests/workflows/rebase`) — fix all issues
- [ ] Commit message prepared

### Step 4: Move LLM session turn to `rebase_session.py` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: create `test_session.py` with retargeted patches / logger names, trim `test_llm_steps.py`; move `_prompt_in_session` via `move_symbol` and fix up (own logger)
- [ ] Quality checks (format, ruff, mypy, pytest unit + `git_integration` on `tests/workflows/rebase`) — fix all issues
- [ ] Commit message prepared

### Step 5: Move prompt tests to `test_prompt.py`, delete `test_llm_steps.py`, final verification — [step_5.md](./steps/step_5.md)

- [ ] Implementation: append the three `rebase_prompt` test classes to `test_prompt.py`; delete `test_llm_steps.py`; run final verification (stale patch targets, no test lost, compact diff, file size)
- [ ] Quality checks (format, ruff, mypy, full unit suite, `git_integration`, pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
