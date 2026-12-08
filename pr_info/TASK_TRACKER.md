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

### Step 1: Move `WORKFLOW_MAPPING` and lookups to `config/workflow_mapping.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, pylint, mypy, pytest, tach, lint-imports, vulture) — fix all issues
- [x] Commit message prepared

### Step 2: `IssueRead.read_at` filled from the issue cache's last check — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 3: Pure adapter `watch_stuck.py`, `Entry.status_first_seen_at`, `Entry.read_at` — [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest, tach, lint-imports, vulture) — fix all issues
- [ ] Commit message prepared

### Step 4: `Options.repo` from `--repo`; `--issue` entry prefix — [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: Watch test harness — `FakeClock.utc()`, reads carry `read_at` — [step_5.md](./steps/step_5.md)

- [ ] Implementation (test-only refactor)
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: Wire `stuck_check` into the watch; rewrite the stuck tests — [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, pylint, mypy, pytest, vulture, check_file_size) — fix all issues
- [ ] Commit message prepared

### Step 7: Docs and skills — [step_7.md](./steps/step_7.md)

- [ ] Implementation (docs and skills)
- [ ] Quality checks (format, pytest on `tests/config`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
