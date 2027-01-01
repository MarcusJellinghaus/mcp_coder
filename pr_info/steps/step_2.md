# Step 2: Remove the CLI layer

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`, then implement step 2.
> Adapt the tests first, then remove the CLI. Do not remove workflow code yet.

## TESTS (first)
- Delete `tests/cli/commands/coordinator/test_vscodeclaude_{cli,rate_limit,trust}.py`.
- `tests/cli/commands/coordinator/conftest.py`: delete `_no_untrusted_launch_keys`.
- `tests/cli/test_main.py`: repoint `test_main_sets_context_before_dispatch` to another
  two-word leaf command (e.g. `check file-size`), do not delete it; delete
  `test_vscodeclaude_no_subcommand_shows_help_hint`.
- `tests/cli/test_pipeline.py`, `test_help.py`: drop the vscodeclaude cases.
- `tests/cli/test_registry.py`: drop the vscodeclaude case; rename the narrow-formatter
  test to `test_only_help_uses_default_formatter`, expecting `["help"]`.
- `tests/workflows/vscodeclaude/test_explain.py`: delete `TestExplainParser`,
  `TestExplainIsWriteFree` and the CLI imports (`TestRenderExplain` stays until step 4).
- `tests/workflows/vscodeclaude/test_active_set_invariant.py`: delete the status test and
  the CLI imports.

Slow / integration: none.

## WHERE / WHAT
- Delete `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py`.
- `src/mcp_coder/cli/registry.py`: remove the three `vscodeclaude*` entries and the two
  names in the `INTERACTIVE DEVELOPMENT` help category; use `gh-tool set-status` as the
  example in the `command_name` docstring.
- `docs/cli-reference.md`: remove the `vscodeclaude launch` / `status` table rows and
  sections, and the `coordinator` section's remark about `vscodeclaude launch`
  (`tests/docs/test_cli_reference.py` checks the table).
- `vulture_whitelist.py`: remove `configure_vscodeclaude_launch`,
  `configure_vscodeclaude_status`, `_no_untrusted_launch_keys`.

## HOW / ALGORITHM / DATA
Pure deletion.
