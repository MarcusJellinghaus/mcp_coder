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

### Step 1: Retry `PermissionError` on the cursor replace and the startup read — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests first (`save_cursor` retry, raise after last attempt, startup read retry), then `_retry`, `_RETRY_ATTEMPTS`/`_RETRY_DELAY`, `save_cursor` and startup read in `tools/jenkins_watch_follow.py`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: One save per burst, give up without crashing — [step_2.md](./steps/step_2.md)

- [x] Implementation: tests first (`_BrokenStdout(ok_writes)`, warn-once on persistent failure, one save per burst with/without `RESULT:`, stdout error saves cursor before failing line), then single save site in `main`, module docstring, and `tool-inventory.md` follower row
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, fix findings
- [ ] PR summary prepared
