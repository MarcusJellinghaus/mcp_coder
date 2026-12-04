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

### Step 1: Extra specs in `_product.py`; correct hints across the langchain package
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, pytest, lint-imports, vulture) — fix all issues
- [x] Commit message prepared

### Step 2: `verify` output — readiness, mlflow, python and adapters hints; deduplicated INSTALL INSTRUCTIONS
See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest, lint-imports, vulture) — fix all issues
- [ ] Commit message prepared

### Step 3: Remove the truststore `ImportError` guards
See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest, lint-imports, vulture) — fix all issues
- [ ] Commit message prepared

### Step 4: import-linter — pin `langchain_ollama`, `ollama`, `google`
See [step_4.md](./steps/step_4.md)

- [ ] Implementation (`.importlinter` config change)
- [ ] Quality checks (lint-imports, pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: Docs — import patterns, stale lines, `python.md`
See [step_5.md](./steps/step_5.md)

- [ ] Implementation (documentation changes)
- [ ] Quality checks (pytest, pylint, mypy, lint-imports, vulture, deptry) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared (title + description)
