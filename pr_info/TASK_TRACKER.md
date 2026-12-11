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

### Step 1: Hook script for `epic-run-operator`, unit tests, CI watch list
See [step_1.md](./steps/step_1.md)

- [x] Implementation: `tests/tools/hooks/__init__.py` + `test_epic_run_operator_allow.py` (tests first), then `tools/hooks/epic_run_operator_allow.py`; add `/tools/hooks/` to `WATCH_LIST` in `.github/workflows/ci.yml`
- [x] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [x] Commit message prepared: `feat(epic_run): add allow hook script for epic-run-operator`

### Step 2: `epic-run-operator` agent and its frontmatter test
See [step_2.md](./steps/step_2.md)

- [x] Implementation: update `tests/icoder/test_repo_agents.py` (`HOOKED_AGENTS`, `_is_allow_hook`), then create `.claude/agents/epic-run-operator.md`
- [x] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [x] Commit message prepared: `feat(epic_run): add epic-run-operator agent`

### Step 3: Redirect fallback — `merge-pr` writes a log, the operator reads it
See [step_3.md](./steps/step_3.md)

- [x] Implementation: update `tests/tools/hooks/test_epic_run_operator_allow.py`, then `MERGE_PR` in `tools/hooks/epic_run_operator_allow.py`; `.claude/agents/epic-run-operator.md` gains `read_file` and the redirect `merge <N>` (exactly one Bash call)
- [x] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [x] Commit message prepared: `fix(epic_run): operator reads merge-pr result from a log file`

### Step 4: `/epic_run` delegates to `epic-run-operator`
See [step_4.md](./steps/step_4.md)

- [x] Implementation: update `tests/icoder/test_repo_skills.py`, then `.claude/skills/epic_run/SKILL.md` and `watch_list_mode.md`
- [x] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [x] Commit message prepared: `fix(epic_run): route merge, branch and status writes through epic-run-operator`

### Step 5: Docs for `epic-run-operator` and the script hook
See [step_5.md](./steps/step_5.md)

- [ ] Implementation: update `agent-permissions.md`, `claude-code.md`, `README.md`, `design-concept.md`, `tool-inventory.md`, `how-it-works.md` and `.claude/CLAUDE.md`
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared: `docs(epic_run): document epic-run-operator and its script hook`

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
