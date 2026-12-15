# Step 10 — Convert the command, provider-resolution and integration-style tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 10 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_10.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_command.py` (incl. its `_validate_mcp_config` ordering fixture → real `.mcp.json`)
- `tests/cli/commands/test_verify_resolve_llm.py`
- `tests/cli/commands/test_verify_integration.py`

## HOW

General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
