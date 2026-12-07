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

### Step 1: `hub/core/log_buffer.py` — ring buffer, level parsing, level rule
See [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `tests/hub/core/test_log_buffer.py`, then `src/mcp_coder/hub/core/log_buffer.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: Register the `"log_buffer"` handler; factories' start level; `log.level` default
See [step_2.md](./steps/step_2.md)

- [x] Implementation: tests in `test_log_file.py` / `test_settings.py`, then `log_handlers.py` and `settings.py`
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 3: `run_hub` applies the saved log level after `engine.start()`
See [step_3.md](./steps/step_3.md)

- [x] Implementation: tests in `tests/hub/ui/test_app.py`, then `src/mcp_coder/hub/ui/app.py` and `vulture_whitelist.py`
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy) — fix all issues
- [x] Commit message prepared

### Step 4: Log dock `hub/ui/log_view.py` + `DOCKS` registration
See [step_4.md](./steps/step_4.md)

- [x] Implementation: tests in `tests/hub/ui/test_log_view.py`, then `log_view.py`, the `DOCKS` entry in `extensions/__init__.py` and `vulture_whitelist.py`
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy) — fix all issues
- [x] Commit message prepared

### Step 5: Docs — architecture §3 / §6 and the `log.level` data-inventory row
See [step_5.md](./steps/step_5.md)

- [x] Implementation: update `docs/hub/architecture.md` and `docs/hub/data-inventory/hub-memory-and-settings.md`
- [x] Quality checks (fast pytest run) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
