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

### Step 1: Move hub test builders to `tests/hub/builders.py` — [step_1.md](./steps/step_1.md)

- [ ] Implementation: create `builders.py` (blocks A and B moved unchanged), rewrite builder imports, update `catalogue_config.py` docstring; collect-only count of `tests/hub` unchanged
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: Move hub test fakes to `tests/hub/fakes.py`, conftest keeps fixtures only — [step_2.md](./steps/step_2.md)

- [ ] Implementation: create `fakes.py` (blocks C and D moved unchanged), conftest fixtures only with rewritten docstring, rewrite remaining conftest imports, fix stale references in `test_fixtures.py` and `docs/hub/architecture.md`; acceptance criteria from step_2.md met
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: compact diff against base branch shows only moves, import lines and the allowed docstring / doc edits
- [ ] PR summary prepared
