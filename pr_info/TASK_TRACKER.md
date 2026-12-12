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

### Step 1: Split `tests/cli/commands/test_init.py` — [step_1.md](./steps/step_1.md)

- [x] Implementation: move deploy-skills and build-py tests into `test_init_deploy_skills.py` and `test_init_build_py.py` (31 tests collected)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Split `tests/cli/commands/test_set_status.py` — [step_2.md](./steps/step_2.md)

- [x] Implementation: move `TestExecuteSetStatus` and its fixtures into `test_set_status_execute.py`, update docstring (18 tests collected)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Split `tests/config/test_label_config.py` — [step_3.md](./steps/step_3.md)

- [ ] Implementation: move bundled-content tests into `test_label_config_bundled.py` and ignore-label tests into `test_label_config_ignore.py` (76 tests collected)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Split `tests/utils/test_folder_deletion.py` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: move staging tests into `test_folder_deletion_staging.py` and helper tests into `test_folder_deletion_helpers.py` (34 tests collected)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Split `tests/utils/test_pyproject_config.py` — [step_5.md](./steps/step_5.md)

- [ ] Implementation: move install-config tests into `test_pyproject_config_install.py` (94 tests collected)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: Split `tests/jenkins_operations/test_diagnostics.py` + final acceptance checks — [step_6.md](./steps/step_6.md)

- [ ] Implementation: move `_session` to `conftest.py`, move 404 tests into `test_diagnostics_404.py`, fix `test_client_artifacts.py` docstring (55 tests collected); run the issue's final acceptance checks listed in step_6.md
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full diff against the base branch
- [ ] PR summary prepared
