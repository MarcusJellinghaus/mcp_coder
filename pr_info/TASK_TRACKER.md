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

### Step 1: `utils/watch_follow.py` — the follower as a stdlib-only module ([step_1.md](./steps/step_1.md))

- [x] Implementation: ported follower tests, `watched_ancestor` walk tests and regex-vs-formatter test, then `src/mcp_coder/utils/watch_follow.py`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `mcp-coder watch --follow FILE` ([step_2.md](./steps/step_2.md))

- [x] Implementation: `TestFollow` tests, then `WATCH_DEFAULTS`, `--follow` option, check in `validate_watch`, dispatch in `execute_watch`, `docs/cli-reference.md`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: `/jenkins_watch` skill calls `mcp-coder watch` ([step_3.md](./steps/step_3.md))

- [ ] Implementation: rewrite `.claude/skills/jenkins_watch/SKILL.md` per the watch contract; acceptance searches clean
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: `/epic_run` skill and list-mode rules call `mcp-coder watch` ([step_4.md](./steps/step_4.md))

- [ ] Implementation: update `.claude/skills/epic_run/SKILL.md` and `watch_list_mode.md` per the watch contract; acceptance searches clean
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Other docs name `mcp-coder watch` / `--follow` ([step_5.md](./steps/step_5.md))

- [ ] Implementation: `.claude/CLAUDE.md`, `docs/hub/watch-contract.md`, `docs/repository-setup/internal.md`, claude-permissions docs, cheat sheet; acceptance searches clean
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
