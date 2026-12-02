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

### Step 1: Free lines in `jenkins_watch.py` — move `Options` / `describe` / `list_line` to `jenkins_watch_output.py` ([step_1.md](./steps/step_1.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, `check_file_size(max_lines=750)`) — fix all issues
- [ ] Commit message prepared

### Step 2: PR check helper `tools/jenkins_watch_prs.py` with unit tests ([step_2.md](./steps/step_2.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 3: Connect the PR check to list mode (`Entry`, `Repo`, `read_repo`, `check_labels`, docs) ([step_3.md](./steps/step_3.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, `check_file_size(max_lines=750)`) — fix all issues
- [ ] Commit message prepared

### Step 4: `/epic_run` handles the PR results (skill text) ([step_4.md](./steps/step_4.md))

- [ ] Implementation (skill text changes)
- [ ] Quality checks (deployed-neutral / deployed-paths tests, fast unit tests) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review — review the full branch diff against the base branch
- [ ] PR summary prepared
