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

### Step 1: Baseline startup measurement — [step_1.md](./steps/step_1.md)

- [x] Implementation (scratch probe run, "Before" table in `pr_info/startup_measurements.md`, probe deleted)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Set-status epilog to a light module (pure move) — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: `SUPPORTED_PROVIDERS` to `mcp_coder/constants.py` (pure move) — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Empty the `cli.commands` and `coordinator` package `__init__`s — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: `execute_coordinator` in `coordinator/commands.py` — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: Registry replaces `command_catalog`; `get_help_text` moves to `cli/help.py` — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: Pipeline and lazy dispatch — [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: Parser helper classes to `cli/help.py`; `add_auto_merge_arg` to `shared_args` (pure move) — [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 9: `build_parser` and two-pass parsing (configure functions still in the parser files) — [step_9.md](./steps/step_9.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 10: Move the `configure_*` functions into the command modules (pure move) — [step_10.md](./steps/step_10.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 11: `CommandContext` and the workflow boundary; create-plan as the pilot — [step_11.md](./steps/step_11.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 12: create-pr, fix-ci, implement, review-* on the shared context — [step_12.md](./steps/step_12.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 13: fix-conflict on the shared context — [step_13.md](./steps/step_13.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 14: Shared project-dir helper; `execute_prompt` at C901 ≤ 15 — [step_14.md](./steps/step_14.md)

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 15: `execute_icoder` at C901 ≤ 15 — [step_15.md](./steps/step_15.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 16: Architecture docs and the "after" measurement — [step_16.md](./steps/step_16.md)

- [ ] Implementation (docs + "After" measurement in `docs/architecture/cli_startup.md`)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, fix findings
- [ ] PR summary prepared
