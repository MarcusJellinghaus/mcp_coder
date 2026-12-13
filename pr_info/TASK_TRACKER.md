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

### Step 1: Config — `ignore_status` flag on ignore labels ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Hub status switch — catalogue lookup, `StatusContributor`, Status column ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Row selectors — `select_active`, `select_kept_merged` ([step_3.md](./steps/step_3.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Repo dialog chore list shows the `ignore_status` label ([step_4.md](./steps/step_4.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Next Action for `ignore_status` parents ([step_5.md](./steps/step_5.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: `(done/total)` counter on every parent row ([step_6.md](./steps/step_6.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 7: `/approve` Action refuses `ignore_status` issues ([step_7.md](./steps/step_7.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 8: `/issue_approve` skill refuses `ignore_status` issues ([step_8.md](./steps/step_8.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch and fix findings
- [ ] PR summary prepared
