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

### Step 1: `commit_changes` label and copied-label stripping

See [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `tests/workflow_steps/test_commit_label.py`, `label` kwarg + `_apply_label` / `_COPIED_STAGE_LABEL` in `workflow_steps/commit.py`
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Bookkeeping commit messages (create-plan, tracker, create-pr)

See [step_2.md](./steps/step_2.md)

- [x] Implementation: update tests, then change the hardcoded messages in `create_plan/core.py`, `task_tracker_prep.py`, `create_pr/core.py`
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: `ReviewConfig.stage_label` and the round-label builder

See [step_3.md](./steps/step_3.md)

- [x] Implementation: tests in `tests/workflows/review/test_config.py`, `stage_label` field + `round_label()` in `workflows/review/config.py`
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 4: Review loop and handoff use the round label

See [step_4.md](./steps/step_4.md)

- [ ] Implementation: new `test_core_commit_labels.py` + updated review tests; `round_log_message`, required `_flush_round_log` message, `_route_to_human(run_number=...)` in `handoff.py`; `pending_log` tuple and fix-commit label in `core.py` (under 750 lines)
- [ ] Quality checks (pylint, mypy, pytest, file size) — fix all issues
- [ ] Commit message prepared

### Step 5: Tracker step helper and single-read function

See [step_5.md](./steps/step_5.md)

- [ ] Implementation: tests in `tests/workflow_utils/test_task_tracker_step.py`; `STEP_HEADER_PATTERN` moved to `task_tracker.py`, `_current_step`, `get_incomplete_tasks_and_step`; classifier imports the pattern
- [ ] Quality checks (pylint, mypy, lint-imports, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: `process_single_task` uses the step for label, session and check loop

See [step_6.md](./steps/step_6.md)

- [ ] Implementation: update implement task-processing tests; `get_incomplete_tasks_and_step` call, `commit_label`, `step_num` in `task_processing.py`, drop `Step (\d+)` regex and `import re`
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary, fix findings
- [ ] PR summary prepared
