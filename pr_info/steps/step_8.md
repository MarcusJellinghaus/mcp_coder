# Step 8 — Parser helper classes to `cli/help.py`; `add_auto_merge_arg` to `shared_args` (pure move)

## Goal
Give the shared parser helpers their final home before the parser files are dissolved (steps 9–10).

## WHERE
- `HelpHintArgumentParser`, `WideHelpFormatter`: `src/mcp_coder/cli/parsers.py` → `src/mcp_coder/cli/help.py`
- `add_auto_merge_arg`: `src/mcp_coder/cli/workflow_parsers.py` → `src/mcp_coder/cli/shared_args.py`
- Users: `cli/main.py`, `cli/parsers.py`, `cli/workflow_parsers.py`, `cli/interactive_parsers.py`,
  `cli/gh_parsers.py`
- Tests: `TestHelpHintArgumentParser` from `tests/cli/test_parsers.py` → `tests/cli/test_help.py`; imports in
  `tests/cli/commands/test_check_branch_status_exit_code.py` and `test_check_branch_status_pr_waiting.py`

## WHAT
Moved unchanged:
- `class HelpHintArgumentParser(argparse.ArgumentParser)` — `error()` prints usage, error and the help hint, exits 2
- `class WideHelpFormatter(argparse.RawDescriptionHelpFormatter)` — `max_help_position=32`
- `def add_auto_merge_arg(parser: argparse.ArgumentParser) -> None`

## HOW
- Use `move_symbol` for each; it rewrites the imports. `cli/help.py` gains `import argparse`, `import sys`,
  `from typing import NoReturn`; it still imports nothing heavier than `mcp_coder.__version__` and the registry.
- Parser files import `WideHelpFormatter` from `.help`; `workflow_parsers.py` imports `add_auto_merge_arg`
  from `.shared_args`.

## Tests (first)
- Move `TestHelpHintArgumentParser` to `tests/cli/test_help.py` importing from `mcp_coder.cli.help`.
- Repoint `from mcp_coder.cli.parsers import HelpHintArgumentParser` in the two check-branch-status tests to
  `mcp_coder.cli.help` (`add_check_parsers` stays in `parsers.py` until step 9).

## DATA
Unchanged.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement step 8 only: move
> `HelpHintArgumentParser` and `WideHelpFormatter` to `src/mcp_coder/cli/help.py` and `add_auto_merge_arg` to
> `src/mcp_coder/cli/shared_args.py` with the `move_symbol` tool, then move / repoint their tests. Pure move per
> `.claude/knowledge_base/refactoring_principles.md`.
