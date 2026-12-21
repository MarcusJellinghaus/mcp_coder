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

### Step 1: Config key `[vscodeclaude] extra_mcp_config` — schema, template, config docs

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Argv — `extra_mcp_config` in `build_claude_argv` and `orchestrate`

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Session-start check and wiring, remaining docs

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the plan
- [ ] PR summary prepared
