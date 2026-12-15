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

### Step 1: `WorkflowAbort` and the `run_guarded` abort branch — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: The workflow runtime (`workflow_utils/runtime.py`) — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Shared formatter-config step (`workflow_steps/commit.py`) — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Convert `create_plan` to a layered workflow script, plus the `workflow_scripts` import contract — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues (the new `workflow_scripts` import contract must pass)
- [x] Commit message prepared

### Step 5: Documentation (`docs/architecture/workflows.md` and references) — [step_5.md](./steps/step_5.md)

- [x] Implementation (documentation)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary and step files
- [ ] PR summary prepared (include the accepted deviations listed in `summary.md`)
