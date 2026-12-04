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

### Step 1: Widen `strip_claude_footers` — [step_1.md](./steps/step_1.md)

- [x] Implementation: parametrized helper tests + `test_strip_footers_case_insensitive`, then `_CLAUDE_LINE` / `_TRAILER_LIKE` regexes and trailing-region algorithm in `workflow_utils/commit_operations.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: Strip prepared commit messages — [step_2.md](./steps/step_2.md)

- [x] Implementation: tests in `test_commit.py` and `test_finalisation.py`, then apply `strip_claude_footers` in `commit_changes` and `run_finalisation`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 3: Strip PR bodies — [step_3.md](./steps/step_3.md)

- [ ] Implementation: `TestParsePrSummaryFooters` tests, then apply `strip_claude_footers` to the body in `parse_pr_summary`
- [ ] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 4: Forbid footers in the commit-file prompts — [step_4.md](./steps/step_4.md)

- [ ] Implementation: `test_commit_file_prompt_forbids_footers`, then add the "no footers" rule to the Implementation, CI Fix and Finalisation prompts in `prompts.md`
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
