# Step 2 — `session_setup.py` imports `MCP_TIMEOUT_MS`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Change only the file listed under WHERE. Run the checks listed at the end;
> all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`

## WHAT

- Delete the module-level copy and its 2-line comment:
  ```python
  # MCP tool timeout (ms) forwarded to subprocesses. See
  # src/mcp_coder/llm/claude_settings.py for the canonical value.
  MCP_TIMEOUT_MS = "30000"
  ```
- `build_subprocess_env(spec, cwd, *, with_project_venv=True) -> dict[str, str]`
  — signature and behaviour unchanged.

## HOW

- Add the import next to the existing relative imports:
  `from ...llm.claude_settings import MCP_TIMEOUT_MS`
- Keep `env["MCP_TIMEOUT"] = MCP_TIMEOUT_MS` as is — it must **pin**
  (overwrite) the value, not default it like `env.py`: vscodeclaude starts
  `claude` without `prepare_llm_environment`.

## ALGORITHM

None — import replaces a local constant.

## DATA

`build_subprocess_env` returns the same dict as before (`MCP_TIMEOUT` = `"30000"`).

## Tests (TDD)

No new test. `tests/workflows/vscodeclaude/test_session_setup_env.py::test_pinned_flags`
keeps asserting the literal `"30000"`, so a changed constant still fails a
vscodeclaude test. Do not change it to the constant.

## Checks

- `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/workflows/vscodeclaude"])`
- Fast unit test suite, pylint, mypy, `run_tach_check`, `run_lint_imports_check`
- `run_format_code`, then commit: `refactor(vscodeclaude): import MCP_TIMEOUT_MS from claude_settings`
