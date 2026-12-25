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

### Step 1: Hold back `nothing-left` until it is confirmed — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests (WC-114 hold tests, WC-79 and WC-71 expectations) + `EpicWatch` hold (`NOTHING_LEFT_HOLD`, `_nothing_left_since`, `_nothing_left_confirmed`) + watch contract (WX-48, constant, `nothing-left` row, WC-79, WC-114)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `mcp-coder watch --follow FILE --important-only` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: tests (follower filter, idle limit with hidden lines, CLI flag, `NOISE` contract tests) + `NOISE` filter in `watch_follow.py` + `--important-only` CLI flag + docs (watch contract `--follow` row and follower paragraph, CLI reference)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Skills — `/epic_run` follows with `--important-only`; `/jenkins_watch` "too old" rule — [step_3.md](./steps/step_3.md)

- [ ] Implementation: edit `epic_run/SKILL.md`, `epic_run/watch_list_mode.md`, `jenkins_watch/SKILL.md`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and fix findings
- [ ] PR summary prepared
