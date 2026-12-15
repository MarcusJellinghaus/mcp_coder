# Step 16 — Convert the required-servers and LLM TEST section tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 16 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_16.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_required_servers.py`
- `tests/cli/commands/test_verify_llm_test_section.py`

## HOW

- `test_verify_required_servers.py:45`: the `required_mcp_servers` patch becomes a `tmp_path` toolkit config
  (recipe row "`required_mcp_servers`"). The `claude_mcp_list` fixture keeps the real `parse_claude_mcp_list` with
  `mcp_coder.utils.mcp_verification.execute_command` patched (outside the verify package), passed as the
  `parse_claude_mcp_list=` probe.
- `test_verify_llm_test_section.py`: the `_print_project_section` re-patch is replaced by a module-level no-op
  fixture named `_mock_print_project_section` that overrides the autouse one, so the real section runs on
  `tmp_path` (the override goes in step 19 with the autouse fixture).
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
