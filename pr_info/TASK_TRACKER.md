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

### Step 1: vscodeclaude time rule (`inactive_since`) — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Reopen migration, phase 1 texts and docs — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Engine run requests — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 4: Change signatures in `_publish`; interactive signature — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 5: Extract `cleanup_session` — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 6: Split stamping from the audit write; audit only on change; grace-aware capacity — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 7: Pure planner for the interactive reconciler — [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 8: Interactive reconciler: the requested-run path — [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 9: Interactive reconciler: back-off on the timer path, wake on expiry — [step_9.md](./steps/step_9.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 10: Bot trigger — [step_10.md](./steps/step_10.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (mypy, ruff, pytest) — fix all issues
- [ ] Commit message prepared

### Step 11: Docs and interval-free texts — [step_11.md](./steps/step_11.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (mypy, ruff, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
