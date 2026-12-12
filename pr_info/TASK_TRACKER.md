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

### Step 1: Schema — `readable` flag, `executor_capacity`, `[epic_run]`, secret guard ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `config_readable.py` helpers + registry; getters in `user_config.py` ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: `get_readable_values(selector)` in `user_config.py` ([step_3.md](./steps/step_3.md))

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Slim `docs/cli-reference.md` (docs only) ([step_4.md](./steps/step_4.md))

- [x] Implementation (docs moved; `docs/cli-reference.md` ≤ 638 lines)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: Document the new keys in `docs/configuration/config.md` ([step_5.md](./steps/step_5.md))

- [ ] Implementation (docs)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: CLI `mcp-coder config get` ([step_6.md](./steps/step_6.md))

- [ ] Implementation (tests + production code + docs)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, fix findings
- [ ] PR summary prepared
