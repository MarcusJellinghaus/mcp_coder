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

### Step 1: Print toolkit VerifyItem hints in `mcp-coder verify` — [step_1.md](./steps/step_1.md)

- [x] Implementation: `_item_rows` helper in `project_toolkit.py` used by `_shared_rows` / `_group_rows`, hint test in `test_project_toolkit.py`, § Verify in `docs/architecture/toolkit-interface.md`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Warn about `test` steps without a JUnit report in `CommandToolkit.verify()` — [step_2.md](./steps/step_2.md)

- [x] Implementation: warning + constants in `command/toolkit.py`, tests in `test_toolkit_describe.py` and `test_project_toolkit.py`, `docs/configuration/toolkits.md`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
