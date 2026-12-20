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

### Step 1: Register and wire the markers `toolkit_integration` and `crash_logging_integration` — [step_1.md](./steps/step_1.md)

- [ ] Implementation: register markers in `pyproject.toml`, wire into `ci.yml`, CLAUDE.md, `.run` XML, `.bat` unit filter; add test rule to `architecture.md`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: Crash-logging tests — re-mark subprocess tests, delete faulthandler subprocess test — [step_2.md](./steps/step_2.md)

- [ ] Implementation: mark two tests in `test_crash_logging.py` `crash_logging_integration`; delete `test_faulthandler_enabled_on_import` and unused import in `test_main.py`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Streaming timeout tests — fakes honour `cancel_event`, fake clock for text stream — [step_3.md](./steps/step_3.md)

- [ ] Implementation: timeout fakes in `test_langchain_streaming_agent.py` honour `cancel_event`; fake clock replaces `time.sleep(2)` in `test_langchain_streaming_timeout.py`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Real toolkit — entry-point smoke test replaces the two real-toolkit unit tests — [step_4.md](./steps/step_4.md)

- [ ] Implementation: new `tests/utils/test_toolkit_entry_points.py`; delete real-toolkit tests in `test_toolkit_runner.py` and `rebase/test_checks.py`; add smoke test step to `upstream-compat-check.yml`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
