# Step 3 — Split `test_verify_mcp_orchestration.py`: MCP config warnings → `test_verify_mcp_config_warnings.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly. Pure test move: move whole classes and change nothing inside them. Edit only imports and the two module docstrings. Finish with all checks green and produce exactly one commit.

## Preconditions

- The collection-count call from the summary reports **472**. If not, write one line with the actual count to `pr_info/.blocked.txt` and stop.
- `tests/cli/commands/test_verify_mcp_config_warnings.py` does not exist. If it does, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tests/cli/commands/test_verify_mcp_orchestration.py` (704 → ~305)
- `tests/cli/commands/test_verify_mcp_config_warnings.py` (new, ~425)

## WHAT

Move `TestMcpConfigWarnings` (18 tests) and `TestMcpConfigWarningsDynamicWidth` (1) = **19 tests**. Each class brings its own class-local `_mock_github` fixture; it moves inside the class unchanged.

`test_verify_mcp_orchestration.py` keeps `TestVerifyMcpAllProviders` = **7 tests**.

## HOW

1. `mcp__mcp-tools-py__move_symbol(source_file="tests/cli/commands/test_verify_mcp_orchestration.py", symbol_names=["TestMcpConfigWarnings", "TestMcpConfigWarningsDynamicWidth"], dest_file="tests/cli/commands/test_verify_mcp_config_warnings.py", dry_run=True)`. Review, then run. If the output needs more than import fix-ups, move the whole classes by hand instead.
2. Imports: each file imports exactly the names it uses, from `mcp_coder.cli.commands.verify`, `verify_formatting`, `verify_sections`, `mcp_coder.utils.mcp_verification` and `.conftest`. Keep the existing import style (`from .conftest import (...)`). Let ruff (F401/F821) confirm.
3. Module docstrings:
   - `test_verify_mcp_config_warnings.py`: `"""Tests for .mcp.json validation and the MCP CONFIG WARNINGS section of verify."""`
   - `test_verify_mcp_orchestration.py`: `"""Tests for the verify orchestrator's MCP server checks across providers."""`

## ALGORITHM (verification)

```
run format_code; mypy; ruff
pytest <UNIT> on both files -> 7 + 19 pass
collection count == 472
check_file_size(max_lines=650): neither file listed
full <UNIT> suite once
```

If a check fails and no edit allowed by this step fixes it, write one line to `pr_info/.blocked.txt` and stop.

## DATA

No runtime data. Test count per file: 7 (`test_verify_mcp_orchestration.py`), 19 (`test_verify_mcp_config_warnings.py`).

## Commit

`run_format_code`, then commit both files:
`refactor(tests): move MCP config warning tests out of test_verify_mcp_orchestration.py`
