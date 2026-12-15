# Step 22 — Move file access, MCP, LLM, smoke test and install-hint code; delete `verify_sections.py`

Read `pr_info/steps/summary.md` first (design change 6). Pure moves per
`.claude/knowledge_base/refactoring_principles.md`; use `move_module` / `move_symbol`. After this step no
`verify_*.py` module remains in `src/mcp_coder/cli/commands/`.

## LLM prompt

> Implement step 22 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_22.md`.
> Move the listed modules and symbols into `src/mcp_coder/cli/commands/verify/` with the project's refactoring tools,
> then delete the empty `verify_sections.py`. Only allowed edits. One commit.

## WHERE

| From (`src/mcp_coder/cli/commands/`) | To (`verify/`) |
|---|---|
| `verify_file_access_section.py` (`_print_file_access_section`) | `file_access.py` |
| `verify_sections.py`: `_reference_project_args`, `_lookup_reference_projects` | `file_access.py` |
| `verify_sections.py`: `_load_mcp_json`, `_validate_mcp_config`, `_DropUnexpandedWarnings` | `mcp.py` |
| `verify/formatting.py`: `_format_mcp_section`, `_format_claude_mcp_section` | `mcp.py` |
| `verify_sections.py`: `_PROVIDER_ENV_VAR`, `_PROVIDER_ENV_SOURCE`, `_print_langchain_readiness_warning` | `llm_provider.py` |
| `verify/formatting.py`: `_format_tools_exposed_section` | `llm_test.py` |
| `verify_mcp_edit_smoke.py` | `mcp_edit_smoke.py` |
| `verify_exit_code.py` (`_collect_install_hints`, `_install_instructions`) | `install_hints.py` |

Delete `verify_sections.py` once empty.

## HOW

- `file_access.py` imports `_load_mcp_json` from `.mcp` (shared helper stays with the MCP CONFIG code).
- `formatting.py` keeps `_format_section`, `_LABEL_MAP`, `_looks_like_key`, `RecordingSectionBuilder`.
- Update importers: `verify/command.py`, `verify/probes.py`, tests in `tests/cli/commands/verify/`.
- `vulture_whitelist.py`: update entries naming moved modules.

## ALGORITHM

None (moves).

## DATA

None.

## Tests

- Test count unchanged; guard test passes.
- `src/mcp_coder/cli/commands/` contains no `verify_*.py`.
