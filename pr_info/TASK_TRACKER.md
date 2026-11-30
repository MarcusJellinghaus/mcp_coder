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

### Step 1: Follower `tools/jenkins_watch_follow.py` with wrappers and tests
See [step_1.md](./steps/step_1.md)

- [x] Implementation: `tests/tools/test_jenkins_watch_follow.py`, `tools/jenkins_watch_follow.py`, real `.sh` / `.bat` wrappers
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: Watcher option `--output FILE`
See [step_2.md](./steps/step_2.md)

- [ ] Implementation: precondition check (#1513 merged), `--output` tests, `tools/jenkins_watch_output.py`, `tools/jenkins_watch.py` wiring, `.sh` / `.bat` usage comments, line budget under 600
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 3: Skill flow and docs
See [step_3.md](./steps/step_3.md)

- [ ] Implementation: precondition check (#1513 skill rows), `SKILL.md`, `.claude/CLAUDE.md`, `tool-inventory.md`, `internal.md`, `claude_cheat_sheet.md`
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
