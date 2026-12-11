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

### Step 1: `resolve_repo_url` helper in `utils/repo_config.py` — [step_1.md](./steps/step_1.md)

- [ ] Implementation: tests in `tests/utils/test_repo_config.py`, then `resolve_repo_url` in `src/mcp_coder/utils/repo_config.py`
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared

### Step 2: `merge-pr --repo` — parser, `Target` threading, PR lookup through the API — [step_2.md](./steps/step_2.md)

- [ ] Implementation: tests in `tests/cli/commands/test_gh_tool_merge_pr.py`, then `--repo` in `cli/gh_parsers.py` and `Target` threading / PR lookup in `cli/commands/merge_pr.py`
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared

### Step 3: Hook — allow the two `--repo` forms — [step_3.md](./steps/step_3.md)

- [ ] Implementation: tests in `tests/tools/hooks/test_epic_run_operator_allow.py`, then `MERGE_PR_SECTION` / `MERGE_PR_REPO` patterns in `tools/hooks/epic_run_operator_allow.py`
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared

### Step 4: `epic-run-operator` agent and `/epic_run` skill — [step_4.md](./steps/step_4.md)

- [ ] Implementation: prose edits in `.claude/agents/epic-run-operator.md` and `.claude/skills/epic_run/SKILL.md`
- [ ] Quality checks (prose tests, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 5: Docs — [step_5.md](./steps/step_5.md)

- [ ] Implementation: update `docs/cli-reference.md`, `docs/configuration/config.md`, `docs/repository-setup/*` and `.claude/CLAUDE.md`
- [ ] Quality checks (full unit suite, mypy, ruff) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
