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

### Step 1: Split `task_processing._run_task` to C901 ≤ 15 — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests for uncovered branches, then extract helpers from `_run_task` and remove its `noqa: C901`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Add `definition.py`; move the tables, comment parts and `append_detail` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: `test_definition.py` (+ moved tests), `definition.py` with `IMPLEMENT`, `append_detail` moved to `blocked.py`, imports and patch targets updated
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Add `steps.py` with every step wrapper; move the tracker-overview helpers — [step_3.md](./steps/step_3.md)

- [ ] Implementation: `test_steps.py` and `count_tracker_tasks` tests, `steps.py`, `log_tracker_overview` / `count_tracker_tasks` in `task_tracker_prep.py`, conftest stub
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Switch `core.py` to the script and `run_workflow`; migrate tests — [step_4.md](./steps/step_4.md)

- [ ] Implementation: rewrite `core.py`, delete `failure_reporting.py` and `test_failure_reporting.py`, migrate tests to the new patch targets
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Import contract, docs, whitelist and stale comments — [step_5.md](./steps/step_5.md)

- [ ] Implementation: `.importlinter`, `docs/architecture/workflows.md`, `docs/hub/data-inventory/repo.md`, `vulture_whitelist.py`, `review/handoff.py` comment, `TrackerPrepError` docstring
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary, including the accepted deviations
- [ ] PR summary prepared (list the accepted deviations from `summary.md`)
