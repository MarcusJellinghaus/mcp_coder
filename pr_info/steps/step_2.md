# Step 2 — Set-status epilog to a light module (pure move)

## Goal
`cli/gh_parsers.py` imports `cli/commands/set_status.py` only for `build_set_status_epilog`, which drags in
`mcp_workspace_github`, `mcp_workspace_git` and `workflows.utils` (→ `workflows/__init__.py`). Move the
epilog builder and `format_status_labels` into a light module.

## WHERE
- New: `src/mcp_coder/cli/set_status_epilog.py`
- Modified: `src/mcp_coder/cli/commands/set_status.py`, `src/mcp_coder/cli/gh_parsers.py`
- Tests: new `tests/cli/test_set_status_epilog.py`; `tests/cli/commands/test_set_status.py`

## WHAT
Moved unchanged (use the `move_symbol` refactoring tool):
- `format_status_labels(labels_config: dict[str, Any]) -> str`
- `build_set_status_epilog() -> str`

## HOW
- `set_status_epilog.py` imports only `logging`, `typing.Any` and
  `from ..config.label_config import get_labels_config_path, load_labels_config`; it has its own module logger
  (the epilog's debug line uses it).
- `set_status.py`: `from ..set_status_epilog import format_status_labels` (it uses it for its error text).
  Keep its own `load_labels_config` / `get_labels_config_path` imports if `execute_set_status` still uses them.
- `gh_parsers.py`: `from .set_status_epilog import build_set_status_epilog`.

## Tests (first)
- Move `test_format_status_labels_*` and `test_build_set_status_epilog_load_failure_returns_neutral_message`
  from `tests/cli/commands/test_set_status.py` into `tests/cli/test_set_status_epilog.py`, importing from
  `mcp_coder.cli.set_status_epilog`; repoint the patch to `mcp_coder.cli.set_status_epilog.load_labels_config`.
  Move any fixture they need (e.g. `full_labels_config`) with them, or to `tests/cli/conftest.py` if other
  tests share it.
- Patches of `mcp_coder.cli.commands.set_status.load_labels_config` in the execute tests stay as long as
  `set_status.py` still imports that name.
- Search the tests for `build_set_status_epilog` / `format_status_labels` and repoint the remaining imports.

## DATA
Unchanged return values.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only: a pure move of
> `format_status_labels` and `build_set_status_epilog` into `src/mcp_coder/cli/set_status_epilog.py`, following
> `.claude/knowledge_base/refactoring_principles.md`. Move their tests to `tests/cli/test_set_status_epilog.py`
> and repoint imports and patch targets. No behaviour change.
