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

### Step 1: Pure core `hub/core/history.py` — entries, `build_history`, formatter; docs §4.13, R-10, D-03
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 2: Shim export of `IssueIdentityMismatchError`; fetch part of `history.py` (`HistoryPayload`, `load_history`); docs `jenkins.md`
See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 3: Row action `HISTORY` and its registration
See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 4: History dialog, `UI_ACTIONS` handler, `hub_ui_integration` test
See [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against `pr_info/steps/summary.md`
- [ ] PR summary prepared
