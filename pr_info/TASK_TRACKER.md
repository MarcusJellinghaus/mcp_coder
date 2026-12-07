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

### Step 1: Map `is_branch_linked_to_issue` over `check_linked_branch`

See [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): parametrised `test_verdict` in `tests/workflow_utils/test_branch_linkage.py`; shim re-exports `check_linked_branch` / `LinkedBranchStatus` in `mcp_workspace_github.py` (`__all__`, docstring, smoke test count 48 → 50, `tach.toml` comment); mapping body in `workflow_utils/branch_linkage.py`
- [ ] Quality checks (pylint, pytest, mypy, lint-imports, tach, vulture) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
