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

### Step 1: `AwaitingBlockerContributor`, registration, table tests — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests (`test_awaiting_blocker.py`, `test_contributor_spec`) + `awaiting_blocker.py` and registration in `CONTRIBUTORS`
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Chained loop test — park → wait → re-analyse → approve — [step_2.md](./steps/step_2.md)

- [ ] Implementation: `tests/hub/test_awaiting_blocker_loop.py` (no production code changes)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 3: Docs — drop `parked`, describe the `awaiting_blocker` contributor — [step_3.md](./steps/step_3.md)

- [ ] Implementation: edit `docs/hub/data-model.md` (§4.3, §4.10) and `docs/hub/data-inventory/status-label.md`
- [ ] Quality checks (format, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
