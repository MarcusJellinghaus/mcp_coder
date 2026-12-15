# Step 14 — Shared project-dir helper; `execute_prompt` at C901 ≤ 15

## Goal
`execute_prompt` (C901 23) and `execute_icoder` (20) repeat the same "existing directory, no git requirement"
validation. Extract it once into `cli/utils.py`, use it in `prompt`, and split `execute_prompt` by
extract-function until C901 ≤ 15. `prompt` keeps its own resolution order and boundary
(`Prompt command failed: %s`, no traceback, no `KeyboardInterrupt` handler).

## WHERE
- `src/mcp_coder/cli/utils.py`: `resolve_existing_project_dir`
- `src/mcp_coder/cli/commands/prompt.py`: extracted helpers; `noqa: C901` removed from `execute_prompt`
- Tests: `tests/cli/test_utils.py`, prompt tests

## WHAT
```python
# cli/utils.py
def resolve_existing_project_dir(project_dir_arg: str | None) -> Path | None:
    """Resolved --project-dir (any existing directory, no git requirement), CWD when omitted.
    Logs the error and returns None when the path is missing or not a directory."""

# cli/commands/prompt.py (private helpers, behaviour unchanged)
def _resolve_resume_session_id(args: argparse.Namespace, provider: str) -> str | None
def _run_streaming(args, provider, output_format, llm_kwargs: dict[str, Any]) -> int
def _run_session_id(args, provider, llm_kwargs: dict[str, Any]) -> int
def _run_json(args, provider, llm_kwargs: dict[str, Any]) -> int
```
`llm_kwargs` = the keyword arguments today's three branches pass in common (`provider`, `timeout`,
`session_id`, `env_vars`, `project_dir`, `mcp_config`, `settings_file`, `inject_prompts`); the streaming and
JSON branches add `branch_name` as today.

## ALGORITHM
```
resolve_existing_project_dir(arg):
    if not arg: return Path.cwd()
    p = Path(arg).resolve()
    if not p.exists(): logger.error("Project directory does not exist: %s", p); return None
    if not p.is_dir(): logger.error("Project path is not a directory: %s", p); return None
    return p
```
`execute_prompt`: `project_dir = resolve_existing_project_dir(...)`; `None` → `return 1`; then
`prepare_llm_environment` in its own `try` / `except RuntimeError` (warning, `env_vars = None`), then the rest in
today's order: Claude cwd → llm → resume session → prompts flag / timeout / output format → mcp → settings →
branch by output format (each branch a helper). The outer `except Exception` stays as it is.

## HOW
- The helper logs with the `cli.utils` logger; texts are identical.
- `_resolve_resume_session_id` holds the `--session-id` / `--continue-session-from` / `--continue-session`
  block verbatim, including its OUTPUT lines.
- Keep the `pylint: disable=too-many-statements` comment only if pylint still needs it.

## Tests (first)
- `resolve_existing_project_dir`: `None` → CWD; missing path → `None` + "Project directory does not exist";
  a file → `None` + "Project path is not a directory"; an existing dir that is not a git repo → resolved path.
- `_resolve_resume_session_id`: priority `--session-id` > `--continue-session-from` > `--continue-session`,
  the "Using explicit session ID" line, langchain vs. claude extraction, the no-files line.
- Existing `execute_prompt` tests stay green unchanged (the behaviour does not change).

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_14.md`. Implement step 14 only: write the tests for
> `resolve_existing_project_dir` and `_resolve_resume_session_id` first, then add the helper to
> `src/mcp_coder/cli/utils.py`, use it in `execute_prompt`, and extract the session-continuation block and the
> output-format branches into functions until `execute_prompt` is at C901 ≤ 15; remove its `noqa: C901`.
> Pure extract-function: output, log texts, order and exit codes unchanged.
