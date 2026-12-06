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

### Step 1: Pure move into `workflows/vscodeclaude/cycle.py` and `intervention.py`

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 2: Extract `status_rows` / `StatusRow` from `display_status_table`

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 3: Unknown issue facts, `fetch_missing`, `decision_log_level`

See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 4: Strict sessions loader

See [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 5: `build_cached_issues_by_repo(..., force_refresh=False)`

See [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 6: `run_launch_cycle(cached_issues_by_repo=...)`

See [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 7: `run_launch_cycle(enabled_repos=...)` and `cleanup_stale_sessions(exclude_repos=...)`

See [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 8: `run_launch_cycle(log_level=...)`

See [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 9: `LaunchOutcome` / `record_outcome`, launch and restart emitters

See [step_9.md](./steps/step_9.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 10: Cleanup outcome emitters and the retry dedupe

See [step_10.md](./steps/step_10.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

### Step 11: `run_launch_cycle(outcomes=...)`, HOLD outcomes and hub docs

See [step_11.md](./steps/step_11.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, ruff, vulture, lint-imports, tach, file size) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
