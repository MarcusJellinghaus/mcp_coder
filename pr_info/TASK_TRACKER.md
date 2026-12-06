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

### Step 1: Packaging extras, install extras and tool configuration — [step_1.md](./steps/step_1.md)

- [ ] Implementation: `hub` / `hub-test` / `hub-test-win` extras, `[tool.mcp-coder.install] extras = "dev,hub-test-win"`, pylint / mypy / deptry config in `pyproject.toml`; docs rows in `docs/configuration/optional-dependencies.md`; drop version floor in `docs/hub/architecture.md` §7
- [ ] Quality checks (pylint, mypy, pytest fast unit tests, ruff, deptry, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

### Step 2: `hub_ui_integration` marker, Qt smoke test, marker lists and CI Qt setup — [step_2.md](./steps/step_2.md)

- [ ] Implementation: `tests/hub/ui/` package (`__init__.py`, `conftest.py`, `test_qt_smoke.py`) written first; register `hub_ui_integration` marker in `pyproject.toml`; add exclusion to `.claude/CLAUDE.md`, `.run/pytest in tests - just unit tests.run.xml`, `tools/get_pytest_performance_stats.bat`; update `.github/workflows/ci.yml` (mypy, pylint, unit-tests, integration-tests)
- [ ] Quality checks (pytest `hub_ui_integration` marker run, fast unit tests, pylint, mypy, ruff, vulture, deptry, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review full branch diff against base branch
- [ ] PR summary prepared
