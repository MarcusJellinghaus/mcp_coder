# Step 3 — Extract `_prepare_checkout` in `session_launch.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only. This is a pure extract-function refactor: behaviour of `prepare_and_launch_session` must not change. Add the small new test, run pylint, mypy and the fast pytest set (all existing `tests/workflows/vscodeclaude/` tests must pass unchanged), run the formatter, and make exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_launch.py`
- Test: `tests/workflows/vscodeclaude/test_session_launch_prepare.py` (or a new `test_prepare_checkout.py` if that file would exceed 750 lines)

## WHAT

```python
def _prepare_checkout(
    folder_path: Path,
    repo_url: str,
    branch_name: str | None,
    repo_vscodeclaude_config: RepoVSCodeClaudeConfig,
) -> None:
    """Clone or update the checkout, validate it, run setup commands, update .gitignore."""
```

It stays in `session_launch.py` so `setup_git_repo`, `validate_target_repo`, `validate_setup_commands`, `run_setup_commands` and `update_gitignore` are looked up through this module's globals — existing tests patch `session_launch.<name>`. Keep the `from .workspace import ...` names unchanged.

## ALGORITHM

```
setup_git_repo(folder_path, repo_url, branch_name)
validate_target_repo(folder_path)
setup_commands = first non-empty value of _SETUP_COMMAND_KEYS[platform.system()] in repo_vscodeclaude_config
if setup_commands: validate_setup_commands(...); run_setup_commands(folder_path, ...)
update_gitignore(folder_path)
```

`prepare_and_launch_session` replaces its inline block (from `setup_git_repo` through `update_gitignore`) with one call `_prepare_checkout(folder_path, repo_url, branch_name, repo_vscodeclaude_config)`, inside the same `try`.

## DATA

Returns `None`; raises whatever the called functions raise.

## Tests (write first)

- `_prepare_checkout` calls, in order, `setup_git_repo(folder, url, None)`, `validate_target_repo(folder)`, `validate_setup_commands` + `run_setup_commands` with the platform's commands, `update_gitignore(folder)` (patch each on `session_launch`, record calls via a shared list, patch `session_launch.platform.system` → `"Windows"`).
- No setup commands configured → `run_setup_commands` not called.
