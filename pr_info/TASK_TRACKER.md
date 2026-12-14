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

### Step 1: Model — `index()` bounds check, `flags()` removed, `multiData`, `PAINT_ROLE` ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Delegate — `RowHeightDelegate` tree-wide, `CellDelegate` per custom column, `paint` via `PAINT_ROLE`, call-count test ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: GIL switch interval in `run_hub` ([step_3.md](./steps/step_3.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: DEBUG timing per tree repaint (`HubTreeView`) ([step_4.md](./steps/step_4.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: DEBUG timing per `build_snapshot` run ([step_5.md](./steps/step_5.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: Per-thread CPU time in stall records ([step_6.md](./steps/step_6.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
