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

### Step 1: `check_label_mismatch` rule function + import contract

See [step_1.md](./steps/step_1.md)

- [x] Implementation: `jenkins_operations/label_mismatch.py`, table tests, `.importlinter` contract `hub_no_jenkins_tools`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 2: Jenkins source — builds, executors, `last_build`, baseline, credentials

See [step_2.md](./steps/step_2.md)

- [x] Implementation: `hub/core/sources/jenkins.py` (`JenkinsSource`, `JENKINS`, `EXECUTORS`, `build_issue`), tests, `SOURCES` registration, `test_sources_are_registered`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 3: Finished-build path — log label, pending label, `FINISHED_BUILDS`

See [step_3.md](./steps/step_3.md)

- [x] Implementation: `FinishedBuild`, `FINISHED_BUILDS`, `_log_label`, `pending_update`, per-path baseline, overlay set / clear, tests in `test_jenkins_finished.py`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 4: Engine tests — blocked Jenkins poll, rate limit does not pause Jenkins

See [step_4.md](./steps/step_4.md)

- [x] Implementation: `tests/hub/core/test_engine_jenkins.py` (blocked poll, GitHub rate limit, failed poll marks facts with error)
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 5: `refresh_issue_in_cache` shim export + `build_refresh` source

See [step_5.md](./steps/step_5.md)

- [x] Implementation: shim export (if missing), `hub/core/sources/build_refresh.py`, tests, `SOURCES` registration, `issue_cache.py` docstring, `test_sources_are_registered`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 6: Jenkins cell contributor + Jenkins column

See [step_6.md](./steps/step_6.md)

- [x] Implementation: `assess/jenkins_cell.py`, `columns/jenkins.py`, tests, registrations, `test_registry_lists_columns_by_order`, `test_contributor_spec`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 7: `open_console` action

See [step_7.md](./steps/step_7.md)

- [x] Implementation: `actions/open_console.py`, tests, `ACTIONS` registration
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 8: Mismatch contributor

See [step_8.md](./steps/step_8.md)

- [x] Implementation: `assess/jenkins_mismatch.py` (`mismatch_facts`, `JenkinsMismatchContributor`), tests, `CONTRIBUTORS` registration, `test_contributor_spec`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 9: CPU source

See [step_9.md](./steps/step_9.md)

- [x] Implementation: `hub/core/sources/cpu.py` (`CpuSource`, `CPU`), tests, `SOURCES` registration, `test_sources_are_registered`
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 10: Footer segments — executors / queue and CPU

See [step_10.md](./steps/step_10.md)

- [x] Implementation: `footer/jenkins.py` (`EXECUTORS_SEGMENT`, `CPU_SEGMENT`), tests, `SEGMENTS` registration, `footer/test_basic.py` assertions
- [x] Quality checks (pylint, pytest, mypy, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 11: `hub_ui_integration` test — Jenkins column and `open_console`

See [step_11.md](./steps/step_11.md)

- [ ] Implementation: `tests/hub/ui/test_jenkins_column.py`; fix regressions in existing `hub_ui_integration` tests
- [ ] Quality checks (pylint, pytest incl. full `hub_ui_integration` suite, mypy, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 12: Docs drift

See [step_12.md](./steps/step_12.md)

- [ ] Implementation: `docs/hub/data-model.md` (§3, §4.7), `docs/hub/open-decisions.md` (D-05, M1)
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
