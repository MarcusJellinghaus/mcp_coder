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

### Step 1: Label data — `hub_labels`, validator, accessor, catalogue, schema doc ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `define-labels` creates hub labels (create-only) ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Favourites selector + Show-filter exemption ([step_3.md](./steps/step_3.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Favourites lift in the publish pipeline ([step_4.md](./steps/step_4.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: Tree sort keeps the Favourites group first ([step_5.md](./steps/step_5.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: Expand the Favourites group once per run (UI extension) ([step_6.md](./steps/step_6.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: `hub/core/notify.py` ([step_7.md](./steps/step_7.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: `--minimized` option, parser, `execute_hub`, CLI docs ([step_8.md](./steps/step_8.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 9: Tray extension — icon, count, menu, close-to-tray ([step_9.md](./steps/step_9.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 10: Tray notifications — start-up gate, coalesced message, click target ([step_10.md](./steps/step_10.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 11: `run_hub --minimized`; Quit / Ctrl+C with the window visible ([step_11.md](./steps/step_11.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 12: Remaining hub docs ([step_12.md](./steps/step_12.md))

- [ ] Implementation (documentation edits; `PINNED` / `notifications` searches before and after)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch, fix all issues found
- [ ] PR summary prepared
