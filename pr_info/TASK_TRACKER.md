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

### Step 1: Move the alert gate and the finish functions out of `merge.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation: create `merge_alerts.py` / `merge_finish.py`, update `merge.py`, consumers, test patch targets and docs
- [x] Quality checks (format, ruff, mypy, targeted + full unit pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Move the alert-gate tests into `test_merge_alerts.py` — [step_2.md](./steps/step_2.md)

- [x] Implementation: move `GateMocks`, `_gate`, `TestRunAlertGate`; clean up `test_merge_helpers.py`; update vulture comment
- [x] Quality checks (format, ruff, mypy, pytest, pylint, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: compact diff `main...HEAD` shows only moves, imports and allowed edits
- [ ] PR summary prepared
