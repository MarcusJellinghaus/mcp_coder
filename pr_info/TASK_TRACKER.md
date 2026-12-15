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

### Step 1: Public rebase interface, in place — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code): rename `_attempt_rebase_and_push` / `_poll_mergeable_state` to public names, add `rebase_and_push_or_reset`, update callers and tests
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `workflow_steps/rebase.py` becomes package `workflow_steps/rebase/` (pure move, part 2a) — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code): move to `rebase/git_only.py`, add package `__init__.py` re-exports, move/rename git-only tests, retarget patch strings, verify test counts unchanged
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Move the LLM rebase modules into `workflow_steps/rebase/` (pure move, part 2b) — [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): move the eight `workflows/rebase*.py` modules and their tests, add `tests/rebase_fixtures.py`, retarget imports / patch targets / caplog logger names, verify test counts unchanged
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: One result type and the thin `mcp-coder rebase` script — [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code): drop `RebaseRunResult`, engine returns `RebaseOutcome` (`needs_human`), rename to `run_llm_rebase`, `exit_code` in `cli/commands/rebase.py`, `workflow_scripts` contract, epilog and docs
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: LLM rebase engine as named steps (C901 ≤ 15) — [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code): `_Run` state object and named step functions, remove `noqa: C901`, update architecture docs
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
