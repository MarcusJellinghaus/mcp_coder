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

### Step 1: Move the python-jenkins message helpers to `diagnostics.py` — [step_1.md](./steps/step_1.md)

- [ ] Implementation: move `_AUTH_FAIL_RE`, `_clean_jenkins_message`, `_http_error_hint` to `diagnostics.py` as public names; move `TestHttpErrorHint` to `test_diagnostics.py`
- [ ] Quality checks (pytest targeted, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 2: Move the Jenkins credentials code to a new `credentials.py` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: move `get_jenkins_config`, `ENV_NAMES`, `JenkinsCredentialsError`, `get_jenkins_credentials` to `credentials.py`; rename `test_client_credentials.py` → `test_credentials.py`, move test classes and `_config`, update the 21 patch targets
- [ ] Quality checks (pytest targeted + 18-test count + full unit suite, mypy, ruff, pylint, vulture, lint-imports, tach, file size ≤ 650, compact diff, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full diff against `main` (moves, imports, renamed names, patch targets and allowed docstring edits only)
- [ ] PR summary prepared
