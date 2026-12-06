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

### Step 1: Shim export of `get_rate_limit_status` / `RateLimitStatus`

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 2: Pure budget policy `hub/core/rate_budget.py`

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 3: Fact source `hub/core/sources/rate_limit.py`

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 4: Footer segment `hub/core/footer/rate_limit.py`

See [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 5: Registration (`app.py`, `SOURCES`, `SEGMENTS`) and engine tests

See [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, pytest, mypy, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 6: Docs

See [step_6.md](./steps/step_6.md)

- [ ] Implementation (doc edits)
- [ ] Quality checks (format, pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
