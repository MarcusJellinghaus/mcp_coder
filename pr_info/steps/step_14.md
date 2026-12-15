# Step 14 — Convert the MCP config-warnings and MCP edit smoke tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 14 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_14.md`.
> Convert the `execute_verify` cases of the listed test files from `patch("mcp_coder.cli.commands.verify….")` to
> `run_verify(fake_probes(...), …)` using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test
> keeps asserting what it asserts today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_mcp_config_warnings.py` (the `execute_verify` cases; the direct
  `_validate_mcp_config` unit tests already use `tmp_path` and stay)
- `tests/cli/commands/test_verify_mcp_edit_smoke.py` (the `execute_verify` cases only; its unit cases are step 18)

## HOW

General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- The converted `execute_verify` cases carry no `"mcp_coder.cli.commands.verify` string; the smoke unit cases
  keep theirs until step 18.
