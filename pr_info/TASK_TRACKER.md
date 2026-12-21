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

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

### Step 1: Remove the unused `real_check_loop` marker
See [step_1.md](./steps/step_1.md)

- [x] Implementation: remove the marker from `pyproject.toml` and the opt-out branch from `_stub_task_checks`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Group check plugin (`MCP_CODER_GROUP_SKIP_CHECK=1`)
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code): helper and hook tests in `tests/test_ci_markers.py`, helpers and hooks in `tests/conftest.py`, `vulture_whitelist.py` entries
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Rewire `ci.yml` and add the guard test
See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code): guard tests, `find_marker_wiring_problems` and `ALLOW_LIST` in `tests/test_ci_markers.py`, `ci.yml` filters/`-rfEs`/JUnit uploads/env var, remove `langchain-integration` job, `coverage.needs`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Docs and docstrings
See [step_4.md](./steps/step_4.md)

- [ ] Implementation: `quality-and-security-checks.md`, `internal.md`, `README.md`, langchain test docstrings; no remaining `langchain-integration` references
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
