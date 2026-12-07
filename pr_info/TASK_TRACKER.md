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

### Step 1: `attention` label data, validator and accessor — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 2: Label catalogue reads `attention` — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 3: `pr_health` fact source (+ registration) — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 4: `PR_CELL` contributor (+ registration) — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 5: `attention` contributor (+ registration) — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 6: `open_pr` row action (+ registration) — [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [ ] Commit message prepared

### Step 7: PR column (+ registration) — [step_7.md](./steps/step_7.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [ ] Commit message prepared

### Step 8: Docs — D-22, R-41, data-model §4.1 / §4.6 / §5.4 — [step_8.md](./steps/step_8.md)

- [ ] Implementation (doc updates)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 9: `hub_ui_integration` test — PR column, tint, `open_pr` — [step_9.md](./steps/step_9.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
