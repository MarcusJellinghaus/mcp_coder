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

### Step 1: Move reason-less function-local imports to module level — [step_1.md](./steps/step_1.md)

- [ ] Implementation: record baseline pass count in summary.md, repoint the 2 tests, move the listed imports
- [ ] Quality checks (format, ruff, pylint, mypy, pytest, lint-imports, tach, file size) — fix all issues
- [ ] Commit message prepared

### Step 2: CLI and vscodeclaude — import at module level, patch where names are looked up — [step_2.md](./steps/step_2.md)

- [ ] Implementation: repoint test patch targets, move the imports, delete false circular-import comments, run final search
- [ ] Quality checks (format, ruff, pylint, mypy, pytest, lint-imports, tach, file size) — fix all issues
- [ ] Commit message prepared

### Step 3: icoder, llm, workflow_utils — import at module level, patch where names are looked up — [step_3.md](./steps/step_3.md)

- [ ] Implementation: repoint test patch targets, move the imports, delete false circular-import comments, run final search
- [ ] Quality checks (format, ruff, pylint, mypy, pytest incl. textual_integration, lint-imports, tach, file size) — fix all issues
- [ ] Commit message prepared

### Step 4: Enforce PLC0415 with documented reasons — [step_4.md](./steps/step_4.md)

- [ ] Implementation: enable PLC0415 + per-file ignores, noqa reasons, remove import-outside-toplevel comments, fix workflow_utils docstrings, docs, acceptance searches
- [ ] Quality checks (format, ruff, pylint, mypy, pytest, lint-imports, tach, file size) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the plan
- [ ] PR summary prepared
