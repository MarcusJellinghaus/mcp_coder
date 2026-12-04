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

### Step 1: Single source in `claude_settings`, used by `env.py` and `session_setup.py`

See [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): add `DISABLE_AUTOUPDATER_DEFAULT`; `env.py` and `session_setup.py` import the constants; local `MCP_TIMEOUT_MS` copy deleted
- [ ] Quality checks (pytest, pylint, mypy, tach, lint-imports, format) — fix all issues
- [ ] Commit message prepared

### Step 2: Templates use the constants; `MCP_TIMEOUT` export only in test-command templates; docs

See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): render baseline probe, update tests, `command_templates.py` uses constants, probe re-run and cleanup, `docs/environments/environments.md`, acceptance greps
- [ ] Quality checks (pytest, pylint, mypy, tach, lint-imports, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
