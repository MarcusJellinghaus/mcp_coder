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

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

### Step 1: [One helper for the first workflow label](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: [One helper for the label swap](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: [Labels on `DispatchRecord`, hub cleanup](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: [Drop `dispatch_workflow`'s unused `workflow_name`](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: [`check_pr_health` takes `repo_url`](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: [`validate_repo_config` returns the config](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: [Remove the direct-fetch fallback](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: [Split `_collect_work`](./steps/step_8.md)

- [x] Implementation (production code; existing tests pass unchanged)
- [x] Quality checks — fix all issues, incl. the issue's limits: C901 ≤ 8 for `_collect_work`, `_collect_repo`, `_check_capacity`, `_read_issues`; `cycle.py` under 750 lines
- [x] Commit message prepared

### Step 9: [Stale docs and "Step N" comments](./steps/step_9.md)

- [x] Implementation (docs and comments only)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: check the full diff against `pr_info/steps/summary.md`
- [ ] PR summary prepared
