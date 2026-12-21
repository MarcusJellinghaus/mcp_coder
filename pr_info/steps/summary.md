# Summary — #1950 CI: run every local test group, show skips, guard against unwired markers

Part of epic #1945 (test tiers). The full requirements, decisions and constraints are in issue #1950; this plan follows them and the KISS review in the planning discussion.

## Goal

- Every local `*integration` marker group runs on push (`textual_integration`, `mlflow_integration` move into `integration-tests`).
- `unit-tests` excludes every registered `*integration` marker (same filter as `test@quick` / `.claude/CLAUDE.md`).
- Skip reasons are visible in the CI log (`-rfEs`); JUnit XML is uploaded as an artifact, also when tests fail.
- A selected marker group that ran no test fails the run, when `MCP_CODER_GROUP_SKIP_CHECK=1`.
- A guard test fails when a registered `*integration` marker is selected by no `ci.yml` job and is not allow-listed.
- The `langchain-integration` CI job goes away (external groups run weekly on Jenkins, AutoRunner#99).
- The unused `real_check_loop` marker goes away.

## Architectural / design changes

1. **Group check plugin (`tests/conftest.py`)** — two pytest hooks plus pure helpers, inactive unless `MCP_CODER_GROUP_SKIP_CHECK=1`.
   - One rule covers both "only skips" and "nothing collected": for every registered `*integration` marker named positively in `-m` (not after `not`), at least one test carrying that marker must have passed or failed. Skips are not counted at all.
   - `pytest_runtest_logreport` collects the keyword names of tests that ran (`call` passed, or failed in any phase) into a module-level set. Under xdist the controller receives every report, with `keywords`.
   - `pytest_sessionfinish` runs the check on the controller only (`workerinput` absent), prints one line per unrun group and turns exit status `OK` into `TESTS_FAILED`.
   - Matching goes through the registered markers (`config.getini("markers")`), so node names such as the `tests/integration/` package never count.
2. **One `-m` parser** — `_marker_terms(expr) -> (positive, negated)` in `tests/conftest.py`, used by the plugin and imported by the guard (`from tests.conftest import ...`, as other tests already do).
3. **Guard test (`tests/test_ci_markers.py`)** — a pure function `find_marker_wiring_problems(registered, workflow_text, allow_list) -> list[str]`:
   - registered markers from `pyproject.toml` via `tomllib`, workflow via `yaml.safe_load`, `-m '...'` of each step's `run:` via one regex (all `-m` values in `ci.yml` are single-quoted);
   - reports: unwired marker, allow-listed marker that is unregistered or selected, marker not excluded by the `unit-tests` filter;
   - `ALLOW_LIST`: `hub_probe_integration` (manual) and the five external groups (weekly Jenkins, AutoRunner#99), each with its reason.
4. **CI topology (`.github/workflows/ci.yml`)** — test jobs become `unit-tests` + `integration-tests` only; `coverage` combines those two. Both test jobs upload their JUnit XML with `if: always()` under names that don't match `coverage-data-*`.

## Files

| File | Change |
|---|---|
| `pyproject.toml` | Remove the `real_check_loop` marker |
| `tests/workflows/implement/conftest.py` | `_stub_task_checks`: drop opt-out branch, `request` parameter, docstring sentence |
| `tests/conftest.py` | Add `_marker_terms`, `_integration_markers`, `_unrun_groups`, `pytest_runtest_logreport`, `pytest_sessionfinish` |
| `tests/test_ci_markers.py` | **New**: plugin helper tests, guard function, `ALLOW_LIST`, guard tests |
| `vulture_whitelist.py` | Whitelist the two hooks (called by pytest, not by code) |
| `.github/workflows/ci.yml` | Filters, `-rfEs`, env var, JUnit uploads, remove `langchain-integration`, `coverage.needs` |
| `docs/repository-setup/quality-and-security-checks.md` | CI events row, `## Tests` section (incl. `MCP_CODER_GROUP_SKIP_CHECK`) |
| `docs/repository-setup/internal.md` | Remove the `langchain-integration.yml` row |
| `docs/repository-setup/README.md` | Remove the `langchain-integration.yml` row |
| `tests/llm/providers/langchain/test_langchain_integration.py` | Module docstring: no reference to the removed workflow file |
| `tests/llm/providers/langchain/conftest.py` | `_is_installed` docstring: no reference to the removed job |

No new packages or folders besides `pr_info/steps/`. No `src/` changes.

## Steps

1. `step_1.md` — remove `real_check_loop`.
2. `step_2.md` — group check plugin in `tests/conftest.py` + its tests.
3. `step_3.md` — rewire `ci.yml` + guard test.
4. `step_4.md` — docs and docstrings.

## Known risk

`textual_integration` and `setup_integration` have not run under the group check on Ubuntu. If a whole group skips there, the first CI run fails `integration-tests` — intended by the issue; a fix may be needed before merge.
