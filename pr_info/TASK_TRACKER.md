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

### Step 1: `mcp_workspace_isolation` contract replaces the script's import rules
See [step_1.md](./steps/step_1.md)

- [x] Implementation: add `mcp_workspace_isolation` contract to `.importlinter`, remove the two `workspace-*-direct-import` rules and `Rule.exclude` from `tools/check_forbidden_calls.py`, delete the four import tests, update `enforcement.md` and `quality-and-security-checks.md`
- [x] Quality checks (lint-imports, pytest, pylint, mypy, ruff, format) — fix all issues
- [x] Commit message prepared

### Step 2: `gh` argv rule in `check_forbidden_calls.py`
See [step_2.md](./steps/step_2.md)

- [x] Implementation: parametrize `git` argv tests over `git`/`gh` and add clean case (tests first), add `gh` rule and docstring updates to `tools/check_forbidden_calls.py`, update `enforcement.md` and `quality-and-security-checks.md`
- [x] Quality checks (pytest, forbidden-calls script, pylint, mypy, ruff, lint-imports, format) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
