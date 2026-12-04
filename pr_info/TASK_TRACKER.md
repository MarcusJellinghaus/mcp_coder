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

### Step 1: `check_pr_health` returns its successful escalations — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `test_checks_escalations.py` + `escalated` accumulator in `_escalate` / `_check_*`, `check_pr_health` returns `dict[int, str]`, export `PR_CREATED_LABEL`, adapt direct helper calls in tests
- [x] Quality checks (pylint, mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Dispatch PR-health escalations in the same coordinator run — [step_2.md](./steps/step_2.md)

- [ ] Implementation: conftest `_no_pr_health` returns `{}`, `TestSameRunDispatch` tests + `_apply_escalations` and re-filter in `_collect_work`, docstring, docs sentences in `jenkins.md` / `coordinator-vscodeclaude.md`
- [ ] Quality checks (pylint, mypy, ruff, lint-imports, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the base branch
- [ ] PR summary prepared
