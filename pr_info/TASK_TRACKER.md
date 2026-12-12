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

### Step 1: Split `actions/test_sessions.py` into open/show file — [step_1.md](./steps/step_1.md)

- [x] Implementation: record baseline collect-only count, move open/show/open-run block to `actions/test_sessions_open.py` with copied helpers, prune imports, verify counts and file sizes
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Split `test_publish.py` into favourites and globals files — [step_2.md](./steps/step_2.md)

- [x] Implementation: record baseline collect-only count, move favourites block to `test_publish_favourites.py` and globals block to `test_publish_globals.py` with copied helpers, prune imports, verify counts and file sizes
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Move `load_history` tests to `test_history_load.py` — [step_3.md](./steps/step_3.md)

- [x] Implementation: record baseline collect-only count, move `load_history` block to `test_history_load.py` with copied helpers, prune imports, verify counts and file sizes
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: Split `assess/test_next_action.py` with shared row helpers — [step_4.md](./steps/step_4.md)

- [ ] Implementation: record baseline collect-only count, create `assess/next_action_rows.py`, move status block to `assess/test_next_action_status.py` and `test_contributor_spec` to `assess/test_contributors.py`, prune imports, verify counts and file sizes
- [ ] Quality checks — fix all issues, including the whole-PR final check in step_4.md (the issue's acceptance criteria require mypy, ruff, pylint, vulture, lint-imports, tach and the full unit suite)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: compact diff against the base branch shows only moves, imports, docstrings, helper copies and `next_action_rows.py`
- [ ] PR summary prepared
