# Step 1 — `DISABLE_AUTOUPDATER_DEFAULT` in `claude_settings.py`, used by `env.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Change only the files listed under WHERE. Run the checks listed at the end;
> all must pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/llm/claude_settings.py`
- `src/mcp_coder/llm/env.py`

## WHAT

```python
# claude_settings.py
MCP_TIMEOUT_MS: str = "30000"            # unchanged
DISABLE_AUTOUPDATER_DEFAULT: str = "1"   # new
```

`prepare_llm_environment(project_dir: Path) -> dict[str, str]` — signature
unchanged.

## HOW

- `env.py`: `from mcp_coder.llm.claude_settings import DISABLE_AUTOUPDATER_DEFAULT, MCP_TIMEOUT_MS`
- Replace the literal default:
  `env_vars["DISABLE_AUTOUPDATER"] = os.environ.get("DISABLE_AUTOUPDATER", DISABLE_AUTOUPDATER_DEFAULT)`
- Docstring of `prepare_llm_environment` ("Returns" section): replace
  `DISABLE_AUTOUPDATER defaults to "1" and MCP_TIMEOUT to "30000"` with wording
  that names the constants, e.g. "DISABLE_AUTOUPDATER defaults to
  `DISABLE_AUTOUPDATER_DEFAULT` and MCP_TIMEOUT to `MCP_TIMEOUT_MS` (both from
  `claude_settings`), each preserving any value already set in the parent
  environment."

## ALGORITHM

None — constant extraction.

## DATA

Return dict of `prepare_llm_environment` unchanged (same keys, same values).

## Tests (TDD)

No new test. The existing value pins in `tests/llm/test_env.py`
(`== "1"`, `== "30000"`, and the preserve-parent-value tests) cover the
behaviour and must keep their literals — do not change them to the constants.

## Checks

- `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/llm/test_env.py"])`
- Fast unit test suite (see `.claude/CLAUDE.md`), pylint, mypy
- `run_format_code`, then commit: `refactor(llm): define DISABLE_AUTOUPDATER default in claude_settings`
