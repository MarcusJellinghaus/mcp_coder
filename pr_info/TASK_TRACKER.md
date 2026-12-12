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

### Step 1: Split `tests/workflow_steps/test_rebase.py` into guards and implement integration tests — [step_1.md](./steps/step_1.md)

- [x] Implementation (move classes to `test_rebase_guards.py` and `tests/workflows/implement/test_core_rebase.py`, copy fixtures/constants, verify collected test count unchanged)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Split `tests/workflow_steps/test_commit.py` into commit/push and formatter tests — [step_2.md](./steps/step_2.md)

- [x] Implementation (move formatter section to `test_commit_formatters.py`, verify collected test count unchanged)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Split `tests/workflow_utils/test_commit_operations.py` and drop duplicate test — [step_3.md](./steps/step_3.md)

- [x] Implementation (move 10 LLM error tests to `test_commit_operations_llm_errors.py`, delete duplicate `TestParseLLMCommitResponse`, verify collected count drops by exactly one)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: verify every original and new file is below 650 lines and the diff shows only moves and allowed edits
- [ ] PR summary prepared
