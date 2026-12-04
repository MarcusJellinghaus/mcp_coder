# Step 1 — Single source in `claude_settings`, used by `env.py` and `session_setup.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Change only the files listed under WHERE. Run the checks listed at the end;
> all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/llm/claude_settings.py`
- `src/mcp_coder/llm/env.py`
- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`

## WHAT

```python
# claude_settings.py
MCP_TIMEOUT_MS: str = "30000"            # unchanged
DISABLE_AUTOUPDATER_DEFAULT: str = "1"   # new
```

- `prepare_llm_environment(project_dir: Path) -> dict[str, str]` — signature
  unchanged.
- `session_setup.py`: delete the module-level copy and its 2-line comment:
  ```python
  # MCP tool timeout (ms) forwarded to subprocesses. See
  # src/mcp_coder/llm/claude_settings.py for the canonical value.
  MCP_TIMEOUT_MS = "30000"
  ```
- `build_subprocess_env(spec, cwd, *, with_project_venv=True) -> dict[str, str]`
  — signature and behaviour unchanged.

## HOW

`env.py`:
- `from mcp_coder.llm.claude_settings import DISABLE_AUTOUPDATER_DEFAULT, MCP_TIMEOUT_MS`
- Replace the literal default:
  `env_vars["DISABLE_AUTOUPDATER"] = os.environ.get("DISABLE_AUTOUPDATER", DISABLE_AUTOUPDATER_DEFAULT)`
- Docstring of `prepare_llm_environment` ("Returns" section): replace
  `DISABLE_AUTOUPDATER defaults to "1" and MCP_TIMEOUT to "30000"` with wording
  that names the constants, e.g. "DISABLE_AUTOUPDATER defaults to
  `DISABLE_AUTOUPDATER_DEFAULT` and MCP_TIMEOUT to `MCP_TIMEOUT_MS` (both from
  `claude_settings`), each preserving any value already set in the parent
  environment."

`session_setup.py`:
- Add the import next to the existing relative imports:
  `from ...llm.claude_settings import MCP_TIMEOUT_MS`
- Keep `env["MCP_TIMEOUT"] = MCP_TIMEOUT_MS` as is — it must **pin**
  (overwrite) the value, not default it like `env.py`: vscodeclaude starts
  `claude` without `prepare_llm_environment`.

## ALGORITHM

None — constant extraction; an import replaces a local constant.

## DATA

- Return dict of `prepare_llm_environment` unchanged (same keys, same values).
- `build_subprocess_env` returns the same dict as before (`MCP_TIMEOUT` = `"30000"`).

## Tests (TDD)

No new test. The existing value pins cover the behaviour and must keep their
literals — do not change them to the constants:
- `tests/llm/test_env.py` (`== "1"`, `== "30000"`, and the
  preserve-parent-value tests).
- `tests/workflows/vscodeclaude/test_session_setup_env.py::test_pinned_flags`
  (`"30000"`), so a changed constant still fails a vscodeclaude test.

## Checks

- `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/llm/test_env.py", "tests/workflows/vscodeclaude"])`
- Fast unit test suite (see `.claude/CLAUDE.md`), pylint, mypy, `run_tach_check`, `run_lint_imports_check`
- `run_format_code`, then commit: `refactor(llm): define Claude env defaults once in claude_settings`
