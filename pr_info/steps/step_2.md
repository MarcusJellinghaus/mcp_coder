# Step 2 — `verify` shows the checked MCP config file

See `pr_info/steps/summary.md` for context. Requires step 1.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement step 2 only, test first: add the verify test for the shown file
> name, watch it fail, then change the MCP CONFIG row label, the two
> `llm_test.py` hints and the `verify --mcp-config` help text. Make all checks
> pass. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify/mcp.py` (`print_mcp_sections`)
- `src/mcp_coder/cli/commands/verify/llm_test.py` (two hint strings)
- `src/mcp_coder/cli/commands/verify/command.py` (`add_mcp_config_arg` help)
- `tests/cli/commands/verify/test_command_mcp.py`

## WHAT / HOW

- `mcp.py`, `print_mcp_sections`:
  - Replace `Row(".mcp.json", marker, message)` with `Row(Path(mcp_config).name, marker, message)`. `Path` is already imported.
  - Update this function's docstring wording from "``.mcp.json``" to "the MCP config file".
- `llm_test.py`:
  - `"-> check the MCP server logs / .mcp.json config"` → `"-> check the MCP server logs / the MCP config file"`.
  - `"-> server connected but exposed 0 tools; check 'alwaysLoad' in .mcp.json"` → `"... check 'alwaysLoad' in the MCP config file"`.
  - Keep the word `alwaysLoad`: `test_llm_test_tools_exposed.py` asserts it.
- `command.py`: `help="Path to the MCP config file for MCP agent smoke test"`.
- Unchanged: `_MCP_CONFIG_HELP` in `cli/shared_args.py` (a test pins it) and `format_mcp_unavailable_message`.

## ALGORITHM

None (string and label changes).

## DATA

The MCP CONFIG row is `Row(<file name of resolved path>, marker, message)`, for
example `.mcp.linux.json  [OK]  well-formed`.

## TESTS

`tests/cli/commands/verify/test_command_mcp.py`: add one test, for example in
`TestVerifyMcpAllProviders`.

- Write `tmp_path / ".mcp.linux.json"` with `_MCP_JSON`.
- `probes = _claude_probes(str(path))`.
- `run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.linux.json")`.
- Read `capsys`, find the line after `MCP CONFIG` that contains
  `.mcp.linux.json`, and assert it contains `well-formed`.
- Do not use `@patch`: verify tests inject fakes through `fake_probes` (see
  `test_no_patch_targets.py`).

Also run `tests/cli/commands/verify/test_llm_test_tools_exposed.py`,
`tests/cli/commands/verify/test_command_llm_test.py` and `tests/cli/test_shared_args.py`.

Slow / integration tests: none.
