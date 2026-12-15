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

### Step 1: Rename `review/steps.py` to `review/after_steps.py` (pure move) — [step_1.md](./steps/step_1.md)

- [x] Implementation: move module and its test file, update imports, patch targets, logger assertions and docstrings
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Review definition (`definition.py`) — [step_2.md](./steps/step_2.md)

- [x] Implementation: `test_definition.py` first, then `ReviewDefinition`, `review_definition`, `review_config`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Abort builder `handoff.review_abort` — [step_3.md](./steps/step_3.md)

- [x] Implementation: `test_review_abort.py` first (ported `_fail` cases + new banner/branch_moved/exc cases), then `review_abort` in `handoff.py`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Run review under the runtime; `review_abort` replaces `_fail` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: update review tests first, then run `body` under `run_workflow` with `review_definition`, replace `_fail` with `raise review_abort(...)`, remove `_fail` and `test_handoff_fail.py`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Review as a layered script (step wrappers + split script) — [step_5.md](./steps/step_5.md)

- [ ] Implementation: update patch targets and write `test_steps.py` first, then new `steps.py`, `RoundState` and split script in `core.py`, `.importlinter` contract, remove both `noqa: C901`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: Architecture docs — [step_6.md](./steps/step_6.md)

- [ ] Implementation: update `docs/architecture/workflows.md` and the `runtime.py` module docstring
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared (including the behaviour deviations from `summary.md`: phase nesting, `issue_number=` keyword)
