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

### Step 1: Move `bot_summary` out of `launch_bot.py`

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Move `bot_config` out of `launch_bot.py`; split `test_bot_config.py`

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Move `launch_bot_records` out of `launch_bot.py`; split `test_launch_bot_records.py`

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Issue acceptance checks pass (file size ≤ 650, collect-only "After" counts, `hub_ui_integration`, compact diff, issue-named checks — see step_3.md)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: compact diff against the base branch shows only moves, imports, patch targets and the allowed edits
- [ ] PR summary prepared
