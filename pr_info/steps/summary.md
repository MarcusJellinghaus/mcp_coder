# Summary — #1691: split `src/mcp_coder/cli/commands/verify.py` (698 lines)

Part of epic #1629. Pure-move refactoring: every touched file ends well below 650 lines.
Rules: `.claude/knowledge_base/refactoring_principles.md` and `docs/processes-prompts/refactoring-guide.md`.
Nothing changes behaviour. The compact diff shows only moved code, imports and the extra edits #1691 allows (listed below).

## Architectural / design changes

`verify.py` is the orchestrator of `mcp-coder verify`. Two self-contained helpers move into sibling modules of the `mcp_coder.cli.commands` package:

| Module | Holds | Lines (approx.) |
|---|---|---|
| `verify.py` | `logger`, `execute_verify`, `_run_verify` (orchestration) | ~560 |
| `verify_mcp_edit_smoke.py` (new) | `_SMOKE_TEST_FILE`, `_smoke_test_skip_reason`, `_run_mcp_edit_smoke_test`: the MCP edit smoke-test row of LLM TEST | ~100 |
| `verify_file_access_section.py` (new) | `_print_file_access_section`: the FILE ACCESS section | ~65 |

Dependency direction (no cycle):

```
verify ──► verify_mcp_edit_smoke ──► llm.interface, mcp_workspace, utils.text_io, utils.verify_render
       └─► verify_file_access_section ──► mcp_workspace, utils.verify_render, verify_sections
```

- Neither new module imports from `verify`, and neither has a logger: the moved functions don't log.
- `verify.py` imports both functions **by name**. `_run_verify` looks `_run_mcp_edit_smoke_test` and `_print_file_access_section` up in `verify`'s globals, so the existing `mcp_coder.cli.commands.verify._run_mcp_edit_smoke_test` patches keep working.
- Patch-target rule: a mock follows the module where the name is **looked up**. After the move:
  - `prompt_llm`, `get_file_access` as used by the smoke test → `mcp_coder.cli.commands.verify_mcp_edit_smoke.<name>`
  - `verify_file_access`, `_lookup_reference_projects` as used by FILE ACCESS → `mcp_coder.cli.commands.verify_file_access_section.<name>`
  - `prompt_llm` for the test prompt, `_run_mcp_edit_smoke_test` → still `mcp_coder.cli.commands.verify.<name>`
- New autouse fixture `_mock_smoke_test_prompt_llm` in `tests/cli/commands/conftest.py` patches `verify_mcp_edit_smoke.prompt_llm` (returns `{"text": "done"}`). Without it, 15 unit tests that run `execute_verify` and patch only `verify.prompt_llm` would reach the real LLM after the move.
- `.importlinter` / `tach.toml`: no change. `mcp_coder.cli` is one layer and one tach module.

Tests move by area. Test-to-test imports follow the existing pattern (`test_prompt_claude_cwd.py` imports from `test_prompt`):

| Old file (lines) | Keeps | New file ← moved |
|---|---|---|
| `test_verify.py` (742) | CLI wiring, PROMPTS, GitHub token, `_looks_like_key`, CONFIG grouping (~510) | `test_verify_sections.py` ← `TestPromptSource`, `TestEnvironmentSection`, `TestProjectSection` (~245) |
| `test_verify_mcp_orchestration.py` (704) | `TestVerifyMcpAllProviders` (~305) | `test_verify_mcp_config_warnings.py` ← `TestMcpConfigWarnings`, `TestMcpConfigWarningsDynamicWidth` (~425) |
| `test_verify_exit_codes.py` (679) | `_make_*` helpers, the `_compute_exit_code` classes (~370) | `test_verify_exit_code_orchestration.py` ← constants, `_MOCK_LLM_RESPONSE`, `TestExitCodeMatrix`, `TestContractViolationExitCode` (~325) |
| `test_verify_jenkins.py` (699) | `verify_jenkins` / rendering tests (~550) | `test_verify_jenkins_orchestration.py` ← `TestJenkinsOrchestration`, `_run_verify_with_jenkins`, `_server_section`, `_jobs_section`, `TestJenkinsExitCodeWiring` (~165) |

`test_verify_mcp_edit_smoke.py` (482) and `test_verify_file_access_section.py` (366) stay in place. Their names already mirror the new modules; only imports, patch targets and stale names change.

## Allowed edits beyond moves (from #1691)

1. Retarget the 18 patch strings listed in step 1.
2. Add the conftest autouse fixture `_mock_smoke_test_prompt_llm`.
3. `vulture_whitelist.py`: add `_._mock_smoke_test_prompt_llm` (step 1). Change the comment naming `test_verify_jenkins.py` as the home of `_._live_jenkins_verify` to `test_verify_jenkins_orchestration.py` (step 5).
4. `test_verify_file_access_section.py`: the `_section` helper calls `verify_file_access_section._print_file_access_section`.
5. Module docstrings: each test file that loses classes gets one that matches what it keeps; each new file gets one.

## `move_symbol` fix-up (from #1629, "Cross-cutting")

- Convert module-qualified call sites or imports that `move_symbol` writes (`new_module.func(...)`) back to plain by-name imports.
- If it imports source-module names back from `verify` into a new module, import them from their real home instead (e.g. `_lookup_reference_projects` from `.verify_sections`). Never import from `verify`.
- Match the package's import style: relative in `src/mcp_coder/cli/commands/`. Add a module docstring. Add no logger.
- If the fix-up gets messy, move whole top-level statements by hand, changing nothing inside them (`refactoring_principles.md`, "How to move").

## Invariants checked in every step

- Test count: unit run of `tests/cli/commands -k verify` collects **472** tests before and after every step.
- `check_file_size(max_lines=650)` does not list any file this step touched or created.
- mypy, ruff and pytest (unit) pass.

Unit marker filter, used everywhere below as `<UNIT>`:

```
not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration
```

Collection-count call:

```
mcp__mcp-tools-py__run_pytest_check(markers=["<UNIT>"], extra_args=["-o", "addopts=", "--collect-only", "-q", "tests/cli/commands", "-k", "verify"])
```

## Files created or modified

Created:
- `src/mcp_coder/cli/commands/verify_mcp_edit_smoke.py`
- `src/mcp_coder/cli/commands/verify_file_access_section.py`
- `tests/cli/commands/test_verify_sections.py`
- `tests/cli/commands/test_verify_mcp_config_warnings.py`
- `tests/cli/commands/test_verify_exit_code_orchestration.py`
- `tests/cli/commands/test_verify_jenkins_orchestration.py`

Modified:
- `src/mcp_coder/cli/commands/verify.py`
- `tests/cli/commands/conftest.py`
- `tests/cli/commands/test_verify_mcp_edit_smoke.py`
- `tests/cli/commands/test_verify_file_access_section.py`
- `tests/cli/commands/test_verify.py`
- `tests/cli/commands/test_verify_mcp_orchestration.py`
- `tests/cli/commands/test_verify_exit_codes.py`
- `tests/cli/commands/test_verify_jenkins.py`
- `vulture_whitelist.py`

Not modified: `.importlinter`, `tach.toml`, `.large-files-allowlist`, `pyproject.toml`, docs.

## Steps

1. Source split + conftest fixture + whitelist entry + 18 retargets (one commit; cannot be split).
2. `test_verify.py` → `test_verify_sections.py`.
3. `test_verify_mcp_orchestration.py` → `test_verify_mcp_config_warnings.py`.
4. `test_verify_exit_codes.py` → `test_verify_exit_code_orchestration.py`.
5. `test_verify_jenkins.py` → `test_verify_jenkins_orchestration.py` + whitelist comment.

Steps 2–5 are independent of each other; each depends only on step 1 being done.
