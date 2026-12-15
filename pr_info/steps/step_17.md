# Step 17 — Convert the CONFIG and PROMPTS section tests to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.
Five small files.

## LLM prompt

> Implement step 17 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_17.md`.
> Convert the listed test files from `patch("mcp_coder.cli.commands.verify….")` to `run_verify(fake_probes(...), …)`
> using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test keeps asserting what it asserts
> today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_config_section.py`, `test_verify_config_width.py`
- `tests/cli/commands/test_verify_sections_config.py`
- `tests/cli/commands/test_verify_prompts_section.py`, `test_verify_prompts_context.py`

## HOW

- `test_verify_prompts_context.py::TestVerifyRedundancyRowUnmoved`: the `load_prompts` / `is_claude_md` /
  `get_project_prompt_path` patches become `tmp_path` fixtures (recipe rows) — `project-prompt = ".claude/CLAUDE.md"`
  in `tmp_path / "pyproject.toml"` and that file created.
- `find_context_claude_md` cases use the `find_context_claude_md=` probe.
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count per file unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted files.
