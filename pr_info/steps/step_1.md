# Step 1 — Remove the unused `real_check_loop` marker

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. One commit: remove the `real_check_loop` marker and its opt-out branch. Run the project's checks; all must pass.

## WHERE

- `pyproject.toml` — `[tool.pytest.ini_options].markers`
- `tests/workflows/implement/conftest.py` — fixture `_stub_task_checks`

## WHAT

- Delete the line `"real_check_loop: opt out of the autouse task_processing.check_and_fix patch in implement tests",` from `markers`.
- New fixture signature: `def _stub_task_checks() -> Iterator[None]:`
- Remove the `if request.node.get_closest_marker("real_check_loop"): yield; return` branch.
- Docstring keeps "Keep process_single_task away from the real check loop and toolkit." and "A test that needs another result patches the same target itself (the innermost patch wins)." — drop the `real_check_loop` clause.

## HOW

- The fixture stays `@pytest.fixture(autouse=True)` and keeps its `patch(..., return_value=CheckOutcome("clean"))` body.
- Remove imports that become unused (e.g. if `pytest.FixtureRequest` was the only use — `pytest` itself is still used by the decorator).
- `vulture_whitelist.py` entry `_._stub_task_checks` stays.

## TESTS

No new test: no test applies the marker (`--strict-markers` would fail at collection if one did). Run the tests under `tests/workflows/implement/`.

## DATA

None.
