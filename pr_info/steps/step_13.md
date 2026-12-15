# Step 13 — Convert the MCP orchestration and MCP servers tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 13 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_13.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_mcp_orchestration.py`
- `tests/cli/commands/test_verify_mcp_servers.py`

## HOW

- `.mcp.json` cases write a real file to `tmp_path` and return its path from `resolve_mcp_config_path`;
  `verify_mcp_servers` raising `ImportError` is a probe with `side_effect=ImportError`.
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
