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

### Step 1: vscodeclaude — no issue number after `/check_branch_status` ([step_1.md](./steps/step_1.md))

- [ ] Implementation: tests first (`test_one_command_check_branch_status_has_no_issue`, `test_multi_command_first_check_branch_status_has_no_issue`), then `_COMMANDS_WITHOUT_ISSUE` + `_first_prompt()` in `session_setup.py`, used in `build_step_argv` and `orchestrate`; docstrings
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 2: `check_branch_status` skill — arguments, `--repo`, remote mode ([step_2.md](./steps/step_2.md))

- [ ] Implementation: rewrite `.claude/skills/check_branch_status/SKILL.md` (frontmatter, `## Arguments`, `## Remote targets`, re-run row)
- [ ] Quality checks (skill-file tests, format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 3: `epic_run` cross-repo bullet and docs ([step_3.md](./steps/step_3.md))

- [ ] Implementation: `epic_run` `## Cross-repo` bullets; `claude_cheat_sheet.md`, `claude-code.md`, `tool-inventory.md` rows
- [ ] Quality checks (skill-file tests, format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
