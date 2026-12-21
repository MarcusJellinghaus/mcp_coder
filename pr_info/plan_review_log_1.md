# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_1.md:54` — medium — The ALGORITHM calls `_load_langchain_config()` with no `try`. Today `_require_langchain_config` catches any exception there and skips with "Could not load langchain config: {exc}". After the rewire, the group's tests would error instead of skip, and that skip has no failing counterpart naming it, which Decision 3 and acceptance item 1 require. Catch the exception in `_missing_langchain_credentials` and return `[f"Could not load langchain config: {exc}"]`, and add a unit test for it.
`pr_info/steps/step_2.md:36` — medium — The plan says to import `CalledProcessError` / `TimeoutExpired` "from `subprocess`, or the names `claude_code_cli` re-raises". A `subprocess` import breaks the `subprocess_isolation` import-linter contract, because `tests` is a source module and only `tests.install.**` is exempt. Name `mcp_coder.utils.subprocess_runner` as the only source, which is what `claude_code_cli.py` and `copilot_cli.py` use. The same applies to the unit tests in steps 2 and 3, which build these exceptions.
`pr_info/steps/step_4.md:43` — low — The fixture calls `missing_jenkins_config()` and then `jenkins_settings()`, so it reads env and config twice. Call `jenkins_settings()` once and skip if any value is empty; this also gives mypy the narrowing it needs without `cast`.
`pr_info/steps/step_6.md:1` — low — Step 6 only adds one line to `python.md`, with no code or tests. `planning_principles.md` says to merge tiny steps, so fold it into step 1, where the first check test is added.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (ALGORITHM around line 54), wrap the `_load_langchain_config()` call in `_missing_langchain_credentials` in try/except Exception and return `[f"Could not load langchain config: {exc}"]`, so the group still skips with that reason instead of erroring. Add a unit test to the step's test list that makes `_load_langchain_config` raise and asserts this message is returned.
- In pr_info/steps/step_2.md (around line 36), name `mcp_coder.utils.subprocess_runner` as the only import source for `CalledProcessError` / `TimeoutExpired`, as `claude_code_cli.py` and `copilot_cli.py` do. Remove the `from subprocess` option, because importing `subprocess` in tests breaks the `subprocess_isolation` import-linter contract. Apply the same import source to the unit tests in steps 2 and 3 that build these exceptions.
- In pr_info/steps/step_4.md (fixture around line 43), call `jenkins_settings()` once and skip if any returned value is empty, instead of calling `missing_jenkins_config()` and then `jenkins_settings()`. Drop any `cast` that becomes unnecessary once the values are narrowed.
- Merge pr_info/steps/step_6.md (the one-line `python.md` addition) into pr_info/steps/step_1.md, where the first check test is added. Delete step_6.md and update any step list or summary that references it.

**Changes**:

applied
applied
applied
applied
applied
