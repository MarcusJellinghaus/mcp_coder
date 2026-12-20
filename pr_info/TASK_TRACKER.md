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

### Step 1: Shim `mcp_coder.utils.toolkit_contract` — [step_1.md](./steps/step_1.md)

- [x] Implementation: shim identity test, `src/mcp_coder/utils/toolkit_contract.py`, `.importlinter` ignore line, CLAUDE.md and architecture doc edits
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Move command-toolkit test helpers into `conftest.py` — [step_2.md](./steps/step_2.md)

- [x] Implementation: move `_script`, `_exit_script`, `_writes_report` into `tests/toolkits/command/conftest.py`; import them in `test_toolkit_run.py`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Contract test for `CommandToolkit` — [step_3.md](./steps/step_3.md)

- [x] Implementation: `tests/toolkits/command/test_toolkit_contract.py` asserting `check_toolkit(CommandToolkit(SAMPLE), tmp_path) == []`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
