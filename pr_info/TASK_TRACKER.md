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

### Step 1: `github_target` helper + `target` in rebase / label_transitions / failure_handling — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests (`test_github_target.py`, URL cases in `test_final_label.py`, `test_failure_handling.py`, `test_rebase_poll_mergeable.py`) + `github_target.py`, `_poll_mergeable_state`, `apply_final_label`, `build_failure_comment`, `post_issue_comment`
- [x] Quality checks (format, pylint, mypy, pytest, lint-imports, tach) — fix all issues
- [x] Commit message prepared

### Step 2: `MergeOutcome.reason` + `rate_limit_reset` on every outcome (bot path) — [step_2.md](./steps/step_2.md)

- [x] Implementation: tests (`test_merge_reasons.py`) + `MergeReason`, `MergeOutcome` fields, reasons set at every outcome site in `merge.py`
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Finish core `finish_merge_outcome` → `(rc, label_written)` — [step_3.md](./steps/step_3.md)

- [x] Implementation: finish-core tests in `test_merge_finish.py` + `finish_merge_outcome`, `finish_auto_merge` delegating to it
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 4: Repo-URL mode in `merge.py` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: tests (`test_merge_repo_url.py`) + `target` parameter, `manager_kwargs` managers, URL-mode branches and comment fields in `run_auto_merge` / `_check_alert_gate`
- [ ] Quality checks (format, pylint, mypy, pytest, file size) — fix all issues
- [ ] Commit message prepared

### Step 5: Hub `MERGE` action, registration and docs — [step_5.md](./steps/step_5.md)

- [ ] Implementation: tests (`tests/hub/core/actions/test_merge.py`) + `hub/core/actions/merge.py`, registration in `ACTIONS`, docs edits (D-26, architecture.md, data-model.md §5.2)
- [ ] Quality checks (format, pylint, mypy, pytest, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 6: `hub_ui_integration` test for the Merge inline button and confirmation — [step_6.md](./steps/step_6.md)

- [ ] Implementation: `tests/hub/ui/test_merge_ui.py` (test only)
- [ ] Quality checks (format, pylint, mypy, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
