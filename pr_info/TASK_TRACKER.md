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

### Step 1: Shared plain-words helpers in `workflow_steps/rebase.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: implement — plain outcome line instead of `Rebase result: <reason>` — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: create_pr — plain outcome lines (pre- and post-creation) — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: merge — plain outcome line and plain comment fields — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: `_attempt_rebase_and_push` step WARNINGs move to INFO — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: merge failure report — `log_failure_banner` + banner in `finish_auto_merge` — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: fix-conflict — plain words in `_fail`'s `Reason` comment field — [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: review — `Rebase gate did not pass (…)` shows `_REBASE_HANDOFF`'s reason text — [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
