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

### Step 1: Close the PR's issues after a merge into a non-default branch — [step_1.md](./steps/step_1.md)

- [ ] Implementation: `tests/workflow_steps/test_merge_close.py`, `_close_merged_issues` called from `squash_merge`, docstrings / help text, vulture whitelist entry removed
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: User docs for the close after a non-default merge — [step_2.md](./steps/step_2.md)

- [ ] Implementation: update `docs/repository-setup/github.md`, `docs/configuration/config.md`, `docs/processes-prompts/processes/10-pr-merge.md`, `docs/cli-reference.md` (stay within the 750-line file-size limit)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: `/epic_run` with a feature branch — [step_3.md](./steps/step_3.md)

- [ ] Implementation: new "Issues with a non-default base" section and pointers in `.claude/skills/epic_run/SKILL.md`, update `watch_list_mode.md` and `.claude/agents/epic-run-operator.md`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and fix any findings
- [ ] PR summary prepared
