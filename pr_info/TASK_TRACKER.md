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

### Step 1: Follower exits 3 when its parent is gone or after the idle limit — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `tests/tools/test_jenkins_watch_follow.py`, `IDLE_LIMIT_SECONDS` / `make_parent_alive()` / `parent_alive` in `tools/jenkins_watch_follow.py`, docs in `.claude/skills/jenkins_watch/SKILL.md` and `docs/repository-setup/internal.md`
- [x] Quality checks (pylint, pytest, mypy, ruff) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the plan
- [ ] PR summary prepared
