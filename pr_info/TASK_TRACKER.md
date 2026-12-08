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

### Step 1: Route all CLI waits through `poll_branch_status` — [step_1.md](./steps/step_1.md)

- [x] Implementation: shim re-exports, `_pr_wait_outcome` / `_ci_heartbeat` / `_poll_ci`, rewire `execute_check_branch_status`, rewrite CI/PR waiting tests and update no-token tests
- [x] Quality checks (pylint, mypy, pytest, lint-imports, tach, vulture, ruff, format) — fix all issues
- [x] Commit message prepared

### Step 2: Update `docs/cli-reference.md` for the new waiting behaviour — [step_2.md](./steps/step_2.md)

- [x] Implementation: update the `### check branch-status` section (`--ci-timeout`, `--wait-for-pr`, failure conditions, behaviour notes)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
