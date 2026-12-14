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

### Step 1: Symbol constants, formatters and the core legend table
See [step_1.md](./steps/step_1.md)

- [x] Implementation: `tests/hub/core/test_legend.py` and formatter tests first, then constants/formatters in `epic.py`, `interactive_session.py`, `basic.py`, `jenkins.py`, `work_order.py`, `groups.py` and new `hub/core/legend.py` with `SYMBOLS`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Render the Symbols section in Help → Legend
See [step_2.md](./steps/step_2.md)

- [x] Implementation: update `tests/hub/ui/test_legend.py` first, then `_symbols_html()` / `SYMBOLS_HEADING` in `hub/ui/legend.py` (drop `TASKS_TEXT` and the `!` line) and `NEXT_ACTION_HEADER_TIP` in `hub/ui/tree_model.py`
- [x] Quality checks — fix all issues (include the `hub_ui_integration` legend tests)
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
