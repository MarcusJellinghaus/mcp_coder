# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:6` — medium — The step prompt limits verification to mypy, ruff and the targeted `test_builds.py` run, then commit. CLAUDE.md says to run the full unit suite once per implement step before completing it. `flatten_builds` (changed here) is also used by the hub, `jenkins_tools` and the client, so add a single full unit-suite run (`run_pytest_check(markers=UNIT)`) to the prompt and the Checks section.
`pr_info/steps/step_2.md:6` — medium — Same gap: only the targeted `test_diagnostics.py` run is required, with no full unit-suite run before the commit. CLAUDE.md requires one per implement step.
`pr_info/steps/step_3.md:7` — medium — Same gap: only `tests/jenkins_operations/` is run. `_wrap_jenkins_error` and `_get_json` change here, and the issue requires `tests/jenkins_tools/` to pass unchanged, but that directory is first exercised in step 4. Require one full unit-suite run in step 3 as well.
`pr_info/steps/step_4.md:71` — low — The `artifact_text` test goes into `test_build_timeline.py`, but `artifact_text` lives in `_sources.py`. The knowledge base says test structure mirrors source structure, so put it in a new `tests/tools/workflow_timing/test_sources.py`, imported via `importlib` as in `test_llm_timing.py`, and update the summary's Files table.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add one full unit-suite run (run_pytest_check with the UNIT markers filter, no path) before the commit, both in the step prompt and in the Checks section, alongside the existing mypy, ruff and targeted test_builds.py checks.
- In pr_info/steps/step_2.md, add one full unit-suite run (run_pytest_check with the UNIT markers filter) before the commit, both in the step prompt and in the Checks section.
- In pr_info/steps/step_3.md, add one full unit-suite run (run_pytest_check with the UNIT markers filter) before the commit, both in the step prompt and in the Checks section. Note that this run covers tests/jenkins_tools/, which must pass unchanged after the _wrap_jenkins_error/_get_json changes.
- In pr_info/steps/step_4.md, move the planned artifact_text test from test_build_timeline.py into a new tests/tools/workflow_timing/test_sources.py, so tests mirror _sources.py. Import the module via importlib as test_llm_timing.py does. Update the Files table in the plan summary to match.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
