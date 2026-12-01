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

### Step 1: `read_issues` — one cache read for several issues of a repo
See [step_1.md](./steps/step_1.md)

- [x] Implementation: tests appended to `tests/tools/test_jenkins_watch_labels_github.py`, `read_issues` in `tools/jenkins_watch_labels.py`, `GitHubCheck.read` wraps it
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: `look_back(names=…)` — finding lines that name the entry
See [step_2.md](./steps/step_2.md)

- [x] Implementation: tests appended to `tests/tools/test_jenkins_watch_since.py`, optional `names` argument in `tools/jenkins_watch_since.py`
- [x] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Helper module `tools/jenkins_watch_issues.py`
See [step_3.md](./steps/step_3.md)

- [ ] Implementation: `tests/tools/test_jenkins_watch_issues.py` and `Entry`, `Repo`, `WatchList`, `setup_issues`, `combined_pattern`, `entry_of`, `found_names`
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 4: Refactor `watch()` onto `Entry` / `Repo` state — no behaviour change
See [step_4.md](./steps/step_4.md)

- [ ] Implementation: pure refactor of `watch()` in `tools/jenkins_watch.py`; existing tests pass unchanged
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: List mode in `watch()` — the `issues=` keyword
See [step_5.md](./steps/step_5.md)

- [ ] Implementation: `tests/tools/test_jenkins_watch_list.py` and list mode in `watch()`
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: `--issues` in `main()`
See [step_6.md](./steps/step_6.md)

- [ ] Implementation: CLI tests appended to `tests/tools/test_jenkins_watch_list.py`, `--issues` argument handling in `main()`
- [ ] Quality checks (format, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 7: Docs — module docstring, wrapper usage lines, `internal.md`
See [step_7.md](./steps/step_7.md)

- [ ] Implementation: docstring of `tools/jenkins_watch.py`, `.sh` / `.bat` usage lines, `docs/repository-setup/internal.md` row
- [ ] Quality checks (format, pylint, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
