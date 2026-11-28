# review-plan review log 1

## Round 1 — 2026-11-29

**Findings**:

`pr_info/steps/step_5.md:66` — medium — Every test of the record and `--check` mocks `git_check_ignore`/`is_git_repository`, so no test runs the real ignore probe or the full loop end to end. Fix: extend the existing npm test in `tests/install/test_setup_integration.py` (marker `setup_integration`). Give it a `.gitignore` with `/.mcp-coder/*`, run `setup`, then `setup --check` → 0, edit `package-lock.json` → `--check` returns 1 and names the file. Put it in step 5, where `--check` first exists. If the parsing of `"No paths are ignored."` is wrong, no record is ever written and the launchers pause on every start.
`pr_info/steps/step_6.md:35` — low — If `check[0]` of a step can't be found statically, it is already reported as an error. `check_setup` still runs and raises `SetupCheckError(timed_out=False)` for the same step, so the error sub-row appears twice. Fix: skip `check_setup`, or drop its error, when the static pass already found an unresolvable `check[0]`.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 66), add an end-to-end test that uses the real ignore probe without mocking git_check_ignore or is_git_repository. Extend the existing npm test in tests/install/test_setup_integration.py (marker setup_integration). The repo gets a .gitignore containing `/.mcp-coder/*`. The test runs `setup`, then checks that `setup --check` returns 0. It then edits package-lock.json and checks that `setup --check` returns 1 and names package-lock.json in its output. This test proves that the "No paths are ignored." parsing and the record write work for real.
- In pr_info/steps/step_6.md (around line 35), stop the duplicate error sub-row. When the static pass already reported that a step's check[0] can't be found, skip check_setup for that step, or drop the SetupCheckError it raises for it. Each step should then show its error once. Add or adjust a test that asserts exactly one error sub-row appears in that case.

**Changes**:

applied
applied
applied

## Round 2 — 2026-11-29

**Findings**:

`pr_info/steps/step_5.md:85` — medium — The `_npm_fixture` in `tests/install/test_setup_integration.py:84` declares `steps = [{ argv = ["npm", "ci"] }]` with no `inputs`. After `package-lock.json` is edited, `setup --check` would still return 0, so the planned end-to-end test would fail. Fix: say that the fixture's step gets `inputs = ["package-lock.json", "package.json"]`, either in `_npm_fixture` or in a fixture variant used only by the `--check` test.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 85), say that the npm step used by the end-to-end `--check` test declares `inputs = ["package-lock.json", "package.json"]`. Add it either to `_npm_fixture` in tests/install/test_setup_integration.py or to a fixture variant used only by the `--check` test. Without those inputs, editing package-lock.json doesn't make `setup --check` return 1.

**Changes**:

applied
applied

## Round 3 — 2026-11-29

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
