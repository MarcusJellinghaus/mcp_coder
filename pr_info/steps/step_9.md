# Step 9 — Convert `test_verify.py` to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.
`test_verify.py` is close to the 750-line limit, so it gets a step of its own.

## LLM prompt

> Implement step 9 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_9.md`.
> Convert `tests/cli/commands/test_verify.py` from `patch("mcp_coder.cli.commands.verify….")` to
> `run_verify(fake_probes(...), …)` using the conversion recipe in `pr_info/steps/step_8.md`. Every converted test
> keeps asserting what it asserts today. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify.py`

## HOW

- `TestVerifyShowsPromptSection`: the `load_prompts` / `is_claude_md` / `get_project_prompt_path` patches become
  `tmp_path` fixtures (recipe rows): a `[tool.mcp-coder.prompts]` table in `tmp_path / "pyproject.toml"` plus the
  prompt files; the redundancy case writes `CLAUDE.md` and points `project-prompt` at it.
- The file must stay under 750 lines (the decorator stacks collapse into one `fake_probes(...)` call, so it should
  shrink); if it does not, write one line to `pr_info/.blocked.txt` and stop.
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count unchanged.
- No string `"mcp_coder.cli.commands.verify` remains in the converted file.
