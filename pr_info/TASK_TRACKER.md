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

### Step 1: Move `JenkinsError` to `client_base.py` and rewrite its importers — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues (incl. issue checks: collect-only test count unchanged; no `JenkinsError` import from `jenkins_operations.client` left in `src/` or `tests/`)
- [x] Commit message prepared

### Step 2: Add `JenkinsClientBase` and move the shared client core — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues (incl. issue checks: `check_file_size(max_lines=650)`, collect-only test count unchanged, compact diff shows only moves, pylint R0401, vulture, lint-imports, tach)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the base branch
- [ ] PR summary prepared
