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

### Step 1: Split `test_watch_epic_mode.py` into event and candidate tests — [step_1.md](./steps/step_1.md)

- [ ] Implementation: record collect-only count, move `pattern_client` .. EOF into new `test_watch_epic_mode_candidates.py` (tests + production code)
- [ ] Quality checks: format, ruff, mypy, collect-only count before == after, unit tests of `tests/jenkins_tools` — fix all issues
- [ ] Commit message prepared

### Step 2: Move `watch_cli --issues` tests out of `test_watch_list.py` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: record collect-only count, move `NOTE` .. EOF into new `test_watch_cli_issues.py`, drop `watch_cli` import and section comment (tests + production code)
- [ ] Quality checks: format, ruff, mypy, collect-only count before == after, unit tests of `tests/jenkins_tools`, then final checks (full unit suite, pylint, vulture, lint-imports, tach, file size ≤ 650, diff review) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: diff against `main` shows only moved blocks, new file headers, the `watch_cli` import removal and the dropped section comment; `src/mcp_coder/jenkins_tools/watch.py` unchanged
- [ ] PR summary prepared (include why `watch.py` stays at 750 lines and the collect-only counts from both steps)
