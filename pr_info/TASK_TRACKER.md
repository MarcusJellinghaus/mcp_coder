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

### Step 1: Pytest rule and unit-filter copies (docs/config only) — [step_1.md](./steps/step_1.md)

- [x] Implementation: replace pytest rule in `.claude/CLAUDE.md`, update architecture doc "Quality gates" bullet, update unit filter in `.run` XML and `tools/get_pytest_performance_stats.bat`
- [x] Quality checks: run the step's `search_files` checks (no old filter left, new filter in all four copies) — fix all issues
- [x] Commit message prepared

### Step 2: Timing tools — classify pytest calls, print the per-step split — [step_2.md](./steps/step_2.md)

- [ ] Implementation: tests first (`test_llm_timing.py`, new `test_analyze_llm_timing.py`, new `test_llm_time_report.py`), then `_pytest_columns` in `extract_llm_timing.py`, `print_pytest_split` in `analyze_llm_timing.py`, `--args-for pytest` in `llm_time_report.py`, README/docstring notes
- [ ] Quality checks: mypy, ruff, targeted tests, then full unit suite once — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
