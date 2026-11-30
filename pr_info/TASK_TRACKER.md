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

### Step 1: Rename the CodeQL key in the verify test mocks — [step_1.md](./steps/step_1.md)

- [x] Implementation: rename `codeql_workflow` → `codeql` in `tests/cli/commands/conftest.py` and `tests/cli/commands/test_verify_github_security_section.py` (after the mcp-workspace precondition check)
- [x] Quality checks (pytest, pylint, mypy, format) — fix all issues
- [x] Commit message prepared

### Step 2: Update the CodeQL row docs in `github.md` and `quality-and-security-checks.md` — [step_2.md](./steps/step_2.md)

- [x] Implementation: edit the Administration row, example row, CodeQL bullet and paragraphs in `docs/repository-setup/github.md`, and the Scorecard note in `docs/repository-setup/quality-and-security-checks.md` (after the mcp-workspace precondition check)
- [x] Quality checks (pytest, pylint, mypy, file size, link anchors, format) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against `main` and address findings
- [ ] PR summary prepared
