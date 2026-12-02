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

### Step 1: Analysis log moves to `.scratch/logs/` and is kept

See [step_1.md](./steps/step_1.md)

- [x] Implementation (supervisor `SKILL.md` log path, `# Run <n>`, log kept; `.claude/CLAUDE.md` scratchpad line)
- [x] Quality checks (format, pytest, pylint, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: `--repo owner/repo` for issue analysis and issue update

See [step_2.md](./steps/step_2.md)

- [x] Implementation (`issue_analyse_supervisor`, `issue_analyse`, `issue_update`, `issue-updater` agent, `docs/repository-setup/README.md`)
- [x] Quality checks (format, pytest, pylint, mypy) — fix all issues
- [x] Commit message prepared

### Step 3: `.claude/skills/epic_run/watch_list_mode.md`

See [step_3.md](./steps/step_3.md)

- [x] Implementation (new `watch_list_mode.md`: results, notes, exit codes tables; `--since` and `--watch-only` paragraphs)
- [x] Quality checks (format, pytest, pylint, mypy) — fix all issues
- [x] Commit message prepared

### Step 4: `/epic_run` skill (`SKILL.md`) and its tests

See [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests first in `tests/icoder/test_repo_skills.py`, then `.claude/skills/epic_run/SKILL.md`)
- [ ] Quality checks (format, pytest, pylint, mypy) — fix all issues
- [ ] Commit message prepared

### Step 5: Launchers and docs name `/epic_run`

See [step_5.md](./steps/step_5.md)

- [ ] Implementation (agent `description:` lines, `agent-permissions.md`, `claude-code.md`, `README.md`, cheat sheet, `development-process.md`, `tool-inventory.md`, `internal.md`)
- [ ] Quality checks (format, pytest, pylint, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the summary and issue #1518
- [ ] PR summary prepared
