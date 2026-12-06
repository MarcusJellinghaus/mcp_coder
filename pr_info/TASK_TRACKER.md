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

### Step 1: Shim exports and `dispatch_lock.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Park selection — `issues_to_park` and the `parked` sink — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Park write — `park_issues` — [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 4: Park gate wired into the cycle; `DispatchRecord` widened; park-gate docs — [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: Hold `dispatch_delay_seconds` after the last dispatch; delay docs — [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: Dispatch lock in `run_dispatch_cycle` — [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 7: CLI handling of the lock, and lock docs — [step_7.md](./steps/step_7.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, ruff, tach, lint-imports, vulture, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary: write the PR title and description
