# Step 12 — Convert the section-wiring, Jenkins and GitHub security tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.

## LLM prompt

> Implement step 12 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_12.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_sections_orchestration.py` (`TestGitWiring` → fixes #1696)
- `tests/cli/commands/test_verify_jenkins_orchestration.py` (per-class `_live_jenkins_verify` → `verify_jenkins=` probe;
  patches on `mcp_coder.jenkins_operations.*` stay)
- `tests/cli/commands/test_verify_github_security_section.py`

## HOW

General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- `TestGitWiring`: assert `probes.prompt_llm` is the fake (no real Claude call).
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
