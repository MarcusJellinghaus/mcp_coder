# review-plan review log 1

## Round 1 — 2027-01-01

**Findings**:

pr_info/steps/step_3.md:52 — medium — TESTS don't cover two of the places where 304 lines must leave the logged count: the `main` header (`N logged requests, K answered with 304`) and the logged column of `print_rhythm`. Add a `capsys` test with a 304 line that asserts both.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (TESTS), add a `capsys` test with a 304 line in the input that asserts 304 lines are left out of the logged count in both the `main` header (`N logged requests, K answered with 304`) and the logged column of `print_rhythm`.

**Changes**:

applied
applied

## Round 2 — 2027-01-01

**Findings**:

pr_info/steps/step_5.md:53 — medium — TESTS never check that the entry points (four script mains, `collect_headless`) print one summary. `skipped` being required doesn't catch a bare `Skipped()` without `with` or `report()`. Add a test over two broken files through at least `collect_headless` and one script main, asserting exactly one warning.
pr_info/steps/step_8.md:40 — medium — TESTS cover only `server_check_spans`, not the new `with Skipped()` around the server-log loop in `build_timeline.main`. A missing report would pass. Add a test of `main` with a fake Jenkins client and two broken server logs, asserting one warning.
pr_info/steps/step_2.md:83 — medium — `test_tool_scripts_start.py` runs scripts in a subprocess that imports `mcp_coder` from whatever is installed, because pytest's `pythonpath=["src"]` doesn't reach it (`live_spenders.py` here, the MLflow and `build_timeline.py` scripts later). Pass `PYTHONPATH=<repo>/src` in the subprocess env, so the test depends on source only.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (TESTS), add a test that runs `collect_headless` and at least one of the four script mains over two broken files and asserts that exactly one skip-summary warning is printed by each.
- In pr_info/steps/step_8.md (TESTS), add a test of `build_timeline.main` with a fake Jenkins client and two broken server logs, asserting exactly one warning from the `with Skipped()` around the server-log loop.
- In pr_info/steps/step_2.md, specify that `test_tool_scripts_start.py` passes `PYTHONPATH=<repo>/src` in the subprocess env, so the scripts import `mcp_coder` from the source tree rather than an installed copy.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2027-01-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
