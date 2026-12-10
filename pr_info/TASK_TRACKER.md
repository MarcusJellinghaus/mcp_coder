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

### Step 1: PR-range gates for the branch why-line and the held rule ([step_1.md](./steps/step_1.md))

- [x] Implementation: `in_pr_range` helper in `pr_cell.py`, why-line gate, `in_range` held-rule gate in `attention.py`; tests in `test_pr_cell.py` and `test_attention.py` written first
- [x] Quality checks (mypy, ruff, pytest on the changed modules) — fix all issues
- [x] Commit message prepared

### Step 2: `pr_health` assesses every active, open, non-parent issue ([step_2.md](./steps/step_2.md))

- [x] Implementation: selection in `PrHealthSource.poll` without the label filter, parents excluded, docstrings; `test_pr_health.py` updated first; docs (`data-model.md`, `architecture.md`, `data-inventory/status-label.md`)
- [x] Quality checks (mypy, ruff, pytest on the changed module, then full unit suite once) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
- [ ] Measure the core and GraphQL API budget (rate-limit footer tooltip) with the hub running on the usual repos, before and after the change, and put the numbers in the PR description
