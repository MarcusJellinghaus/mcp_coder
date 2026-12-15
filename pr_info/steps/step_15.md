# Step 15 — Convert `test_verify_alignment.py` to fake probes

Read `pr_info/steps/summary.md` first (design changes 2, 3, section 7 "Tests"). Tests only; no source change.
The alignment tests drive every section at once, so they get a step of their own.

## LLM prompt

> Implement step 15 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_15.md`.
> Convert `tests/cli/commands/test_verify_alignment.py` from `_make_verify_mocks` / `patch(...)` to
> `run_verify(fake_probes(...), …)` using the conversion recipe in `pr_info/steps/step_8.md`. Per-section column
> checks stay. One commit.

## WHERE (files to convert)

- `tests/cli/commands/test_verify_alignment.py` (stops using `_make_verify_mocks`)

## HOW

- The end-to-end alignment smoke test builds its probes from `fake_probes(...)` with the values
  `_make_verify_mocks` supplied today (Claude OK, MLflow not installed, MCP servers OK, Claude MCP list connected,
  `.mcp.json` well-formed → a real file in `tmp_path`).
- The `patch.object(verify_sections, "version", …)` (line ~132) becomes `package_version=` on the direct
  `_print_environment_section` call; the `_print_project_section` re-patch (line ~176) is replaced by a module-level
  no-op fixture named `_mock_print_project_section` that overrides the autouse one, so the real section runs on
  `tmp_path` (the override goes in step 19 with the autouse fixture).
- Per-section column checks are unchanged; only the setup changes.
- General rules: "HOW (all conversion steps)" in `pr_info/steps/step_8.md`.

## ALGORITHM / DATA

None (mechanical conversion).

## Tests

- Test count unchanged.
- No string `"mcp_coder.cli.commands.verify` and no `patch.object` on a verify module remains in the file.
