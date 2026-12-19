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

### Step 1: Coordinator dispatch of `status-11` (mapping, templates, priority)

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Repo flag `issue_conversation` and the coordinator gate

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Hub — flag on `RepoRef`, pickup warning leaves flag-off issues out

See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Native-blocker exemption for `status-11` / `status-11i` in `ignore_reasons`

See [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: Workflow comments — GitHub commands are not answers; rerun text

See [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: `/analyse` GitHub Action generator and `define-labels` flag

See [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: Docs — processes, cheat sheet, matrix, hub, README

See [step_7.md](./steps/step_7.md)

- [ ] Implementation (docs)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 8: Docs — setup, configuration and reference pages

See [step_8.md](./steps/step_8.md)

- [ ] Implementation (docs)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review all changes against the issue and the plan
- [ ] PR summary prepared
