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

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

### Step 1: `builds.parse_build` and `BUILD_QUERY` — [step_1.md](./steps/step_1.md)

- [x] Implementation: `parse_build` tests + `BUILD_QUERY` test in `test_builds.py`, then `BUILD_QUERY` and `parse_build` in `builds.py`; `flatten_builds` uses `parse_build`
- [x] Quality checks: mypy, ruff, targeted pytest (`tests/jenkins_operations/test_builds.py`), full unit suite once — fix all issues
- [x] Commit message prepared

### Step 2: `diagnostics.diagnose_artifact_404` — [step_2.md](./steps/step_2.md)

- [x] Implementation: `TestDiagnoseArtifact404` in `test_diagnostics.py` (build 200 / build 404 delegating / probe error), then `diagnose_artifact_404` in `diagnostics.py`
- [x] Quality checks: mypy, ruff, targeted pytest (`tests/jenkins_operations/test_diagnostics.py`), full unit suite once — fix all issues
- [x] Commit message prepared

### Step 3: `JenkinsClient.get_build`, `get_build_artifacts`, `download_artifact` — [step_3.md](./steps/step_3.md)

- [x] Implementation: new `tests/jenkins_operations/test_client_artifacts.py`, then `_wrap_jenkins_error(relative_path)`, `_get_json(build_number)` and the three public methods in `client.py`
- [x] Quality checks: mypy, ruff, targeted pytest (`tests/jenkins_operations/`), full unit suite once, `check_file_size(max_lines=750)` — fix all issues
- [x] Commit message prepared

### Step 4: `tools/workflow_timing/` uses the public client API — [step_4.md](./steps/step_4.md)

- [ ] Implementation: new `tests/tools/workflow_timing/test_sources.py`, then `_sources.py` (`artifact_text` via `download_artifact`; remove `jenkins_handle`, `build_artifacts`), `build_timeline.py`, `logging_coverage.py`; no `._client` / `._session` / `protected-access` left
- [ ] Quality checks: mypy, ruff, targeted pytest (`tests/tools/workflow_timing/`), full unit suite once — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch; fix findings
- [ ] PR summary prepared
