# Step 2 — Split `test_verify.py`: section-helper tests → `test_verify_sections.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly. Pure test move: move whole classes and change nothing inside them. Edit only imports, the two module docstrings and comments left with nothing under them. Finish with all checks green and produce exactly one commit.

## Preconditions

- The collection-count call from the summary reports **472**. If not, write one line with the actual count to `pr_info/.blocked.txt` and stop.
- `tests/cli/commands/test_verify_sections.py` does not exist. If it does, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/cli/commands/test_verify.py` (742 → ~510)
- `tests/cli/commands/test_verify_sections.py` (new, ~245)

## WHAT

Move `TestPromptSource` (2 tests), `TestEnvironmentSection` (8) and `TestProjectSection` (5) = **15 tests**. These classes call the `verify_sections` helpers directly.

`test_verify.py` keeps `TestVerifyCommandIntegration`, `TestVerifyShowsPromptSection`, `TestVerifyGithubTokenSource`, `TestLooksLikeKey`, `TestConfigGrouping` and the helpers `_VERIFY`, `_make_args`, `_minimal_llm_response`, `_claude_ok`, `_run_verify_with_entries`, `_config_block` = **21 tests**.

Do **not** put `TestProjectSection` into the existing `test_verify_project_section.py`: its module-level autouse `_stub_toolkit` would change the moved tests' setup.

## HOW

1. `mcp__mcp-tools-py__move_symbol(source_file="tests/cli/commands/test_verify.py", symbol_names=["TestPromptSource", "TestEnvironmentSection", "TestProjectSection"], dest_file="tests/cli/commands/test_verify_sections.py", dry_run=True)`. Review, then run. If the output needs more than import fix-ups, move the whole classes by hand instead.
2. Remove the `# ── Project section tests ──` comment from `test_verify.py`: nothing is left under it.
3. Imports the new file needs, roughly: `sys`, `Path`, `pytest`, `_print_environment_section`, `_print_project_section` and `_prompt_source` from `mcp_coder.cli.commands.verify_sections`, `SectionBuilder`, and `_LABEL_WIDTH`, `_MARKER_SLOT_WIDTH`, `_assert_value_at_column`, `_expected_value_column`, `_format_row` from `tests.cli.commands.conftest`. Let ruff (F401/F821) confirm the exact set in both files.
4. Module docstrings:
   - `test_verify_sections.py`: `"""Tests for the verify_sections helpers: prompt source, ENVIRONMENT and PROJECT sections."""`
   - `test_verify.py`: `"""Tests for the verify command: CLI wiring, PROMPTS and GitHub token rows, CONFIG grouping."""`

## ALGORITHM (verification)

```
run format_code; mypy; ruff
pytest <UNIT> on tests/cli/commands/test_verify.py and test_verify_sections.py -> 21 + 15 pass
collection count == 472
check_file_size(max_lines=650): neither file listed
full <UNIT> suite once
```

If a check fails and no edit allowed by this step fixes it, write one line to `pr_info/.blocked.txt` and stop.

## DATA

No runtime data. Test count per file: 21 (`test_verify.py`), 15 (`test_verify_sections.py`).

## Commit

`run_format_code`, then commit both files:
`refactor(tests): move verify_sections helper tests out of test_verify.py`
