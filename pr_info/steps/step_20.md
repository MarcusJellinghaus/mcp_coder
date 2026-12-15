# Step 20 — Create the `verify/` package; move the tests to the mirror folder

Read `pr_info/steps/summary.md` first (design change 6, section 7 "Tests"). Pure moves per
`.claude/knowledge_base/refactoring_principles.md`. The package shadows `verify.py`, so `verify.py` is moved (and
thereby deleted) in this same commit.

## LLM prompt

> Implement step 20 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_20.md`.
> Move `verify.py` → `verify/command.py` and `verify_probes.py` → `verify/probes.py`, add a docstring-only
> `verify/__init__.py`, update the two callers, and move the verify tests into `tests/cli/commands/verify/` under
> their final names. Only allowed edits (imports, patch strings, test-setup files). One commit.

## WHERE

Source:
- `src/mcp_coder/cli/commands/verify.py` → `src/mcp_coder/cli/commands/verify/command.py` (`move_file`)
- `src/mcp_coder/cli/commands/verify_probes.py` → `src/mcp_coder/cli/commands/verify/probes.py`
- New `src/mcp_coder/cli/commands/verify/__init__.py` — docstring only (#1845); **no** import of `execute_verify`
- `src/mcp_coder/cli/main.py`, `src/mcp_coder/cli/commands/__init__.py` → `from .commands.verify.command import execute_verify` /
  `from .verify.command import execute_verify`

Tests (`move_file`, then fix imports):
- New `tests/cli/commands/verify/__init__.py`, `tests/cli/commands/verify/conftest.py` — receives the verify-only
  helpers from `tests/cli/commands/conftest.py` (`fake_probes`, `run_verify`, `_SpyBuilder`, `_make_args`,
  `_claude_ok`, `_langchain_ok`, `_langchain_fail`, `_minimal_llm_response`, `_SMOKE_ROW`, `toolkit_with_ruff`, …);
  helpers also used by non-verify tests stay in the parent conftest
- `TestVerifyAuthDisplay` from `tests/cli/commands/test_auth_error_display.py` → `verify/test_command_auth_error.py`

| From `tests/cli/commands/` | To `tests/cli/commands/verify/` |
|---|---|
| `test_verify.py` | `test_command.py` |
| `test_verify_command.py` | `test_command_basic.py` |
| `test_verify_orchestration.py` | `test_command_orchestration.py` |
| `test_verify_orchestration_env.py` | `test_command_env.py` |
| `test_verify_sections_orchestration.py` | `test_command_sections.py` |
| `test_verify_resolve_llm.py` | `test_command_resolve_llm.py` |
| `test_verify_integration.py` | `test_command_integration.py` |
| `test_verify_exit_codes.py`, `_git.py`, `_github.py` | `test_command_exit_codes.py`, `_git.py`, `_github.py` |
| `test_verify_exit_code_orchestration.py` | `test_command_exit_code_cli.py` |
| `test_verify_alignment.py` | `test_command_alignment.py` |
| `test_verify_jenkins_orchestration.py` | `test_command_jenkins.py` |
| `test_verify_github_security_section.py` | `test_command_github_security.py` |
| `test_verify_config_section.py`, `test_verify_config_width.py` | `test_command_config.py`, `test_command_config_width.py` |
| `test_verify_prompts_section.py`, `test_verify_prompts_context.py` | `test_command_prompts.py`, `test_command_prompts_context.py` |
| `test_verify_sections_config.py` | `test_command_sections_config.py` |
| `test_verify_mcp_orchestration.py`, `_mcp_servers.py`, `_mcp_config_warnings.py`, `_required_servers.py` | `test_command_mcp.py`, `test_command_mcp_servers.py`, `test_command_mcp_config_warnings.py`, `test_command_required_servers.py` |
| `test_verify_llm_test_section.py` | `test_command_llm_test.py` |
| `test_verify_format_section_basic.py`, `test_verify_label_map.py` | `test_formatting.py`, `test_formatting_label_map.py` |
| `test_verify_format_mcp_section.py` | `test_mcp_format.py` |
| `test_verify_tools_exposed.py` | `test_llm_test_tools_exposed.py` |
| `test_verify_install_hints.py` | `test_install_hints.py` |
| `test_verify_mcp_edit_smoke.py` | `test_mcp_edit_smoke.py` |
| `test_verify_project_section.py`, `_project_keys.py`, `_setup.py`, `_toolkit_rows.py`, `_check_type_hints.py` | `test_project.py`, `test_project_keys.py`, `test_project_setup.py`, `test_project_toolkit.py`, `test_project_toolkit_type_hints.py` |
| `test_verify_render.py`: the `_print_retired_env_var_warning` tests | `test_config.py` |
| `test_verify_render.py`: the rest | `test_project_render.py` |
| `test_verify_sections.py`: `TestPromptSource` | `test_prompts.py` |
| `test_verify_sections.py`: `TestProjectSection` | `test_project.py` (appended to the moved `test_verify_project_section.py`; if it would exceed 750 lines, `test_project_section.py`) |
| `test_verify_sections.py`: the rest (`TestEnvironmentSection`) | `test_environment.py` |
| `test_verify_file_access_section.py` | `test_file_access.py` |
| `test_verify_no_patch_targets.py` | `test_no_patch_targets.py` |

Mixed files are split by the module each class tests: move the whole file with `move_file` to the row marked "the
rest", then move the listed classes (with the imports they need) into their target file by hand — whole classes
only, per the refactoring principles.

`test_verify_parser.py` (CLI parser) stays where it is.

## HOW

- `command.py` relative imports gain one dot (`...llm` → `....llm`, `.verify_sections` → `..verify_sections`).
- Test imports: `from mcp_coder.cli.commands.verify.command import execute_verify`,
  `from mcp_coder.cli.commands.verify.probes import VerifyProbes, real_probes`; `from .conftest import …` inside the
  new folder; tests that imported parent-conftest helpers import `from ..conftest import …`.
- `tests/integration/test_verify_llm_integration.py` imports from the new paths.
- `vulture_whitelist.py` comments naming moved test files → new names.
- #1766: if its CLI registry (string target) already exists on this branch, point it at
  `mcp_coder.cli.commands.verify.command`.

## ALGORITHM

None (moves).

## DATA

None.

## Tests

- Total test count unchanged; markers unchanged; `TestVerifyAuthDisplay` runs from its new file.
- `import mcp_coder.cli.commands.verify as verify_pkg` succeeds and `not hasattr(verify_pkg, "execute_verify")`
  (import statement, not a string, so the guard test stays green).
