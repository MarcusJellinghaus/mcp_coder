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

## Round 2 — 2026-12-21

**Findings**:

`pr_info/steps/step_4.md:69` — medium — The check test passes `jenkins_settings()` values, typed `str | None`, straight into `JenkinsClient(server_url: str, username: str, api_token: str)`. mypy is `strict`, and the `tests.*` override turns off only `union-attr` and `unreachable`, so this gives `arg-type` errors and step 4 cannot finish with green checks. The fix is to narrow the values as the fixture does (`{k: v for k, v in settings.items() if v}` after the `missing` assert), or to assert each value.
`pr_info/steps/summary.md:36` — low — The summary says the `jenkins_test_setup` fixture uses `jenkins_settings()` / `missing_jenkins_config()`, and line 70 repeats it. Step 4 (lines 42–44) now calls only `jenkins_settings()`. The summary should match step 4.
`pr_info/steps/step_1.md:22` — low — `mcp-coder init` copies `.claude/knowledge_base/python.md` into every mcp-tools-py repo. The example sentence states as fact that "each external test group has one credential check test (`test_<group>_configured`)", which is false in other repos and reads as a requirement for them. It should be worded as a permitted exception instead, e.g. "Exception: a credential check test for an external test group may fail instead of skipping, naming what is missing, …".

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 69), narrow the `jenkins_settings()` values before passing them to `JenkinsClient(server_url, username, api_token)`, so mypy strict raises no `arg-type` errors. Either reuse the fixture's pattern (`{k: v for k, v in settings.items() if v}` after the `missing` assert) or assert that each value is not None.
- In pr_info/steps/summary.md (lines 36 and 70), describe the `jenkins_test_setup` fixture as calling only `jenkins_settings()`, matching step_4.md lines 42–44. Remove the mention of `missing_jenkins_config()` for the fixture.
- In pr_info/steps/step_1.md (around line 22), reword the sentence planned for `.claude/knowledge_base/python.md` as a permitted exception rather than a statement of fact about every repo. For example: "Exception: a credential check test for an external test group (`test_<group>_configured`) may fail instead of skipping, naming what is missing, …".

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
