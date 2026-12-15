# Step 11 — Convert the orchestration tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 11 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_11.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_orchestration.py` (incl. its per-class autouse fixtures)
- `tests/cli/commands/test_verify_orchestration_env.py`

## HOW

- `test_verify_orchestration.py:427`: the `_format_mcp_section` spy becomes an output assertion (recipe row
  "`_format_mcp_section` spy").
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
