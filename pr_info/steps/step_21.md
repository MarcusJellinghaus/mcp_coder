# Step 21 — Move formatting, environment, config, prompts and project modules into the package

Read `pr_info/steps/summary.md` first (design change 6). Pure moves per
`.claude/knowledge_base/refactoring_principles.md`; use `move_module` / `move_symbol`.

## LLM prompt

> Implement step 21 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_21.md`.
> Move the listed modules and symbols into `src/mcp_coder/cli/commands/verify/` with the project's refactoring tools.
> Only allowed edits. One commit.

## WHERE

| From (`src/mcp_coder/cli/commands/`) | To (`verify/`) |
|---|---|
| `verify_formatting.py` (all, incl. `RecordingSectionBuilder`) | `formatting.py` |
| `verify_toolkit_rows.py` | `project_toolkit.py` |
| `verify_setup.py` | `project_setup.py` |
| `verify_project_keys.py` | `project_keys.py` |
| `verify_sections.py`: `_ENVIRONMENT_PACKAGES`, `_OPTIONAL_PACKAGES`, `_PYTHON_EXTRA`, `_print_environment_section` | `environment.py` |
| `verify_sections.py`: `_RETIRED_ENV_VARS`, `_print_retired_env_var_warning` | `config.py` |
| `verify_sections.py`: `_prompt_source` | `prompts.py` |
| `verify_sections.py`: `_format_code_row`, `_print_project_section` | `project.py` |

`_format_mcp_section`, `_format_claude_mcp_section` and `_format_tools_exposed_section` stay in `formatting.py`
for now (moved in step 22).

## HOW

- Module docstrings of the new files: one line each saying which section they hold (allowed boilerplate); drop
  stale "nothing here reaches back into verify.py" sentences (stale names).
- Update importers: `verify/command.py`, remaining `verify_sections.py`, `verify_file_access_section.py`,
  tests (`tests/test_pyproject_config.py` → `verify.environment._PYTHON_EXTRA`, `tests/utils/test_no_toolkit_error.py`,
  `tests/llm/providers/langchain/test_langchain_{base_url_shape,contract_rows,verification}.py` → `verify.formatting`).
- Docs or tests that check source paths: update the path only.

## ALGORITHM

None (moves).

## DATA

None.

## Tests

- Test count unchanged; the guard test still passes (no new patch strings).
- Each moved module under 750 lines.
