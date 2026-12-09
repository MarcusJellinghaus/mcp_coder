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

### Step 1: Split `create_plan/core.py` into `constants.py`, `prompts.py` and `core.py`

See [step_1.md](./steps/step_1.md)

- [ ] Implementation: move `FAILURE_LABELS`/`PLAN_CREATION_LABEL` to `constants.py` and the prompt chain to `prompts.py`; fix imports, `__init__.py`, test patch targets and texts
- [ ] Quality checks (format, mypy, ruff, lint-imports, tach, pytest `tests/workflows/create_plan`, silent-mock and no-`.core`-import searches) — fix all issues
- [ ] Commit message prepared

### Step 2: Make the create_plan tests mirror the source, then verify everything

See [step_2.md](./steps/step_2.md)

- [ ] Implementation: rename `test_prompt_execution.py` → `test_prompts.py`, fix its importer, move `TestValidateOutputFiles` to `test_prerequisites.py`
- [ ] Quality checks (22 + 5 tests pass, file sizes, silent-mock search, compact diff, mypy, ruff, pylint, vulture, lint-imports, tach, full unit suite) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full diff against the base branch; it shows only moves, imports and allowed edits
- [ ] PR summary prepared
