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

### Step 1: Delete the old watcher code, its tests and the orphaned helpers — [step_1.md](./steps/step_1.md)

- [x] Implementation (delete watcher modules, launchers and their tests; remove `GROUP_NAME`, `issue_pattern`, `log_label`; update tests, docstrings, `tach.toml`, `vulture_whitelist.py`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Skills — drop the old watcher, use the build tools — [step_2.md](./steps/step_2.md)

- [x] Implementation (edit `.claude/skills/jenkins_watch/SKILL.md` and `.claude/skills/epic_run/SKILL.md`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Live docs — drop the old watcher — [step_3.md](./steps/step_3.md)

- [x] Implementation (delete `docs/hub/watch-test-mapping.md`; edit hub and repository-setup docs; final leftover search)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
