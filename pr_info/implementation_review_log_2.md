# review-implementation review log 2

## Round 1 — 2026-12-15

**Findings**:

`tests/cli/commands/verify/conftest.py:266` — low — The "exit 1 ⇔ `[ERR]` row" invariant can never fail. `_SpyBuilder.add()` collects rows from the same `add()` call that sets the recorder flag, so the assertion compares the recorder with itself. An `[ERR]` printed outside `RecordingSectionBuilder.add()`, such as a bare `print`, would go unnoticed. The issue requires the check to use row markers rather than text, so this only weakens the test; it is not a bug.
`src/mcp_coder/cli/commands/verify/probes.py:59` — low — `diagnose_setup` is typed `Callable[..., Any]` (also at `verify/project.py:52`), although `install/setup_state.py` exports `SetupProblem` / `SetupState`. mypy therefore can't check the `(problems, setup_state)` tuple that `setup_rows` unpacks; the other probe fields have concrete return types.

**Decisions**:

tasks

- In src/mcp_coder/cli/commands/verify/probes.py:59 and src/mcp_coder/cli/commands/verify/project.py:52, replace the `Callable[..., Any]` type of `diagnose_setup` with a concrete signature that returns the `(problems, setup_state)` tuple, using the `SetupProblem` / `SetupState` types exported by `install/setup_state.py` (e.g. `Callable[..., tuple[list[SetupProblem], SetupState]]`, matching the real function's parameters). If a runtime import would create a cycle or break the import-linter contracts, import the types under `TYPE_CHECKING`. Then run mypy so that the unpacking in `setup_rows` is type-checked.

**Changes**:

applied
applied

## Round 2 — 2026-12-15

**Findings**:

`vulture_whitelist.py:680` — low — `_._no_toolkit_verify` is stale. The fixture was removed from `test_verify_setup.py` and no new one was added in `verify/test_project_setup.py`. The comment at lines 676–677 ("an autouse fixture stubbing verify_toolkit") is stale too. The issue asks for the whitelist entries to be updated.
`vulture_whitelist.py:311` — low — `_._claude_mcp_list` is stale. `verify/test_command_required_servers.py` has no fixture registered as `name="claude_mcp_list"` any more; its only aliased fixture is `name="execute"`.
`src/mcp_coder/cli/commands/verify/project_keys.py:4` — low — The module docstring says the rows "never feed `ok` / `prompts_ok`", but `prompts_ok` no longer exists. What keeps the exit code unchanged is the `[WARN]` marker, because the recorder only counts `[ERR]` rows.
`src/mcp_coder/cli/commands/verify/llm_provider.py:101` — low — The `_print_langchain_readiness_warning` docstring says its single call site is "the else-branch of the langchain gate in `execute_verify`". The call is now in `print_llm_provider_sections` (`verify/llm_provider.py`).

**Decisions**:

tasks

- In vulture_whitelist.py around line 680, remove the stale `_._no_toolkit_verify` entry and the comment at lines 676-677 that describes an autouse fixture stubbing verify_toolkit. The fixture no longer exists in tests/cli/commands/verify/. Run vulture afterwards to confirm the whitelist has no stale entries left and no new findings.
- In vulture_whitelist.py around line 311, remove the stale `_._claude_mcp_list` entry and any comment that belongs only to it, because no fixture is registered as `name="claude_mcp_list"` any more. Only add an entry for `name="execute"` if vulture reports that fixture.
- In the module docstring of src/mcp_coder/cli/commands/verify/project_keys.py (line 4), remove the reference to `ok` / `prompts_ok`. State instead that these rows use the `[WARN]` marker, so they never affect the exit code: the recorder counts only `[ERR]` rows.
- In the `_print_langchain_readiness_warning` docstring in src/mcp_coder/cli/commands/verify/llm_provider.py (around line 101), replace the stale call-site description (the else-branch of the langchain gate in `execute_verify`) with its actual single call site, `print_llm_provider_sections`.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
