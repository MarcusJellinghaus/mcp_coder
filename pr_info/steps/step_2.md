# Step 2 — Split `generate_commit_message_with_llm` (extract function, behaviour unchanged)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`: extract one helper per step from `generate_commit_message_with_llm` in `src/mcp_coder/workflow_utils/commit_operations.py` and remove its `noqa: C901` and `pylint: disable=too-many-statements`. Behaviour and tests stay unchanged. One commit.

## WHERE

- `src/mcp_coder/workflow_utils/commit_operations.py` (only this file)

## WHAT

Private helpers in the same module, above `generate_commit_message_with_llm`. Each returns `(value, error)` with exactly one of them `None` (the staging helper returns only the error):

```python
def _stage_changes(project_dir: Path) -> str | None: ...
def _read_staged_diff(project_dir: Path) -> tuple[str | None, str | None]: ...
def _load_commit_prompt() -> tuple[str | None, str | None]: ...
def _request_commit_message(
    project_dir: Path,
    base_prompt: str,
    git_diff: str,
    *,
    provider: str,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
) -> tuple[str | None, str | None]: ...
def _validate_commit_message(response: str) -> tuple[str | None, str | None]: ...
```

(Use the type `prepare_llm_environment` actually returns for `env_vars`.)

## HOW

- Each helper holds the existing `try` / `except` block of its step verbatim: the same log calls, the same `exc_info=True`, the same error texts, the same `except ClaudeAPIError` before the broad `except` in the LLM helper.
- `_request_commit_message` builds `full_prompt`, does the size warning, `get_branch_name_for_logging`, `prompt_llm(...)["text"]` and the empty-response check.
- `_validate_commit_message` does `parse_llm_commit_response`, `strip_claude_footers`, the empty / long / empty-first-line checks.
- `prepare_llm_environment(project_dir)` stays the first statement after the debug log, outside any `try`: its errors keep propagating.
- Names the tests patch (`stage_all_changes`, `get_git_diff_for_commit`, `get_prompt`, `prompt_llm`, `prepare_llm_environment`, `get_branch_name_for_logging`, …) stay imported in this module.
- Remove `# pylint: disable=too-many-statements  # noqa: C901  # complexity baseline, #1891`.

## ALGORITHM

```
env_vars = prepare_llm_environment(project_dir)
error = _stage_changes(project_dir);                    if error: return False, "", error
git_diff, error = _read_staged_diff(project_dir);       if git_diff is None: return False, "", error
base_prompt, error = _load_commit_prompt();             if base_prompt is None: return False, "", error
response, error = _request_commit_message(...);        if response is None: return False, "", error
message, error = _validate_commit_message(response);    return (True, message, None) if message else (False, "", error)
```

## DATA

- Public signature and return `tuple[bool, str, str | None]` unchanged.

## TESTS

- No test changes. Run `tests/workflow_utils/test_commit_operations.py`, `test_commit_operations_default_args.py`, `test_commit_operations_llm_errors.py`, `tests/cli/commands/test_commit.py`.
- Slow / integration tests: none.
