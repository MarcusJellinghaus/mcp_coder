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

### Step 1: Shared blocker helpers, `BLOCKER_CASES` and environment check ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 2: Coordinator skips natively blocked issues ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 3: Issue stats filter and count natively blocked issues ([step_3.md](./steps/step_3.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 4: PR health skips natively blocked issues ([step_4.md](./steps/step_4.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 5: vscodeclaude starts/restarts no session for natively blocked issues ([step_5.md](./steps/step_5.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 6: vscodeclaude assessment records `blocked_label` / `dependency_blocked` ([step_6.md](./steps/step_6.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports, file size) — fix all issues
- [ ] Commit message prepared

### Step 7: vscodeclaude `SessionAction.HOLD` (decide, display, cleanup) ([step_7.md](./steps/step_7.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, lint-imports, file size) — fix all issues
- [ ] Commit message prepared

### Step 8: Jenkins watcher treats an open native blocker like an ignore label ([step_8.md](./steps/step_8.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, file size) — fix all issues
- [ ] Commit message prepared

### Step 9: Documentation ([step_9.md](./steps/step_9.md))

- [ ] Implementation (docs + vscodeclaude module docstring)
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
