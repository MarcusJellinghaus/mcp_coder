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

### Step 1: `local_path` config and `RepoRef.local_path`
See [step_1.md](./steps/step_1.md)

- [x] Implementation: tests for schema / `RepoRef.local_path` loading, then `user_config.py` schema + template, `repos.py`, `docs/configuration/config.md` row
- [x] Quality checks (pylint, mypy, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 2: No-issue session spec at run time
See [step_2.md](./steps/step_2.md)

- [x] Implementation: tests in `test_session_setup_flow.py`, `test_session_spec.py`, `test_workspace_startup_script.py`, then `SessionSpec.issue_number: int | None`, `REPO_BANNER_TEMPLATE`, `render_banner` / `orchestrate` / `_claude_settings_ok` branches, `create_startup_script` annotation
- [x] Quality checks (pylint, mypy, lint-imports, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 3: Extract `_prepare_checkout` in `session_launch.py`
See [step_3.md](./steps/step_3.md)

- [x] Implementation: `_prepare_checkout` tests, then extract-function refactor in `prepare_and_launch_session` (behaviour unchanged)
- [x] Quality checks (pylint, mypy, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 4: `repo_session.py` — no-issue launch and `local_path` open
See [step_4.md](./steps/step_4.md)

- [x] Implementation: `test_repo_session.py` (launch paths, remote check, cleanup survival), then `repo_session.py` (`get_repo_folder_path`, `prepare_and_launch_repo_session`, `open_local_clone`)
- [x] Quality checks (pylint, mypy, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 5: Hub actions `open_repo_session` / `verify_repo` and folder resolver
See [step_5.md](./steps/step_5.md)

- [x] Implementation: `tests/hub/core/actions/test_repo_extras.py`, then `hub/core/actions/repo_extras.py` and registration in `ACTIONS`
- [x] Quality checks (pylint, mypy, lint-imports, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 6: Repo settings entries (`settings_ui.py`)
See [step_6.md](./steps/step_6.md)

- [x] Implementation: `test_settings_ui_repo_extras.py` + updated `test_repo_settings_registered`, then `ChoreIssue`, five new `RepoSetting` entries and value callbacks
- [x] Quality checks (pylint, mypy, fast pytest set, formatter) — fix all issues
- [x] Commit message prepared

### Step 7: Repo dialog widgets, chores list, Verify output, `hub_ui_integration` test
See [step_7.md](./steps/step_7.md)

- [ ] Implementation: `test_repo_extras_ui.py`, updated dialog tests and config isolation fixtures, then `link` / `button` / `text` / `chores` widgets, `show_chores_dialog`, `_LAUNCH_BUTTONS`, `UI_ACTIONS["verify_repo"]`
- [ ] Quality checks (pylint, mypy, fast pytest set, `hub_ui_integration` pytest, formatter) — fix all issues
- [ ] Commit message prepared

### Step 8: Docs
See [step_8.md](./steps/step_8.md)

- [ ] Implementation: update `docs/hub/` (open-decisions D-19, data-model, data-inventory, requirements R-104) to match steps 1–7
- [ ] Quality checks (formatter, search `docs/hub` for contradicting wording) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
