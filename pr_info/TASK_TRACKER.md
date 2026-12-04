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

### Step 1: `jenkins_operations/executor.py` — Executor conventions and `find_waiting_build`
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 2: Credentials function and client factory; clear message for blank credentials
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 3: `utils/repo_config.py` — repo config load/validate and `configured_executor_jobs`
See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 4: `workflow_utils` — `LABEL_CHANGE` log-line pattern
See [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 5: `workflow_utils` — `ignore_reasons` for the watcher's ignore rule
See [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 6: Builds and download tools into `jenkins_tools`; `log_files.py`; package wiring
See [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 7: Classifier into `jenkins_tools`
See [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 8: Watcher helper modules into `jenkins_tools`
See [step_8.md](./steps/step_8.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [ ] Commit message prepared

### Step 9: Watch loop and `watch_cli` (`main`, `run`); watcher launcher
See [step_9.md](./steps/step_9.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch; address findings
- [ ] PR summary prepared (goal, design changes, intended behaviour changes, files moved/deleted)
