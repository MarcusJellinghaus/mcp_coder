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

### Step 1: `issue_cache` interval 3 min → 70 s ([step_1.md](./steps/step_1.md))

- [ ] Implementation: interval assertion, footer tooltip wording and `_duration` tests; `IssueCacheSource.interval = 70 s`, `_duration` / `_stretch_line` in `footer/rate_limit.py`; docs (data-model §4.2, hub-memory-and-settings.md)
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared

### Step 2: `jenkins` source publishes `STARTED_BUILDS` ([step_2.md](./steps/step_2.md))

- [ ] Implementation: move fakes to `tests/hub/core/sources/jenkins_fakes.py`, `test_jenkins_started.py`; `StartKey`, `STARTED_BUILDS`, `_start_pairs`, pair tracking in `JenkinsSource`; docs (data-model §3 row)
- [ ] Quality checks (mypy, ruff, targeted pytest) — fix all issues
- [ ] Commit message prepared

### Step 3: `build_refresh` re-reads the issue of a started build ([step_3.md](./steps/step_3.md))

- [ ] Implementation: `test_build_refresh_started.py`; start trigger, retries, shared read loop in `build_refresh.py`; docs (data-model §5.2)
- [ ] Quality checks (mypy, ruff, targeted pytest, full unit suite) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
- [ ] Measure the steady-state GitHub request cost of the 70 s `issue_cache`: run the hub live before and after the change, read core / search / GraphQL budget from the rate-limit footer over a fixed window, and record the numbers in the PR description (see summary.md "PR note").
