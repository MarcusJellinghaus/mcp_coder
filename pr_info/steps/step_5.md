# Step 5 — iCoder check

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2) and this file. Implement step 5 only: add
> the tests to `tests/icoder/test_env_setup.py` first, then the change in
> `setup_icoder_environment` and its caller in `cli/commands/icoder.py`. Run pylint, mypy
> and the fast unit tests (`-n auto`, integration markers excluded); all must pass.
> One commit.

## WHERE

- `src/mcp_coder/icoder/env_setup.py` — `setup_icoder_environment`
- `src/mcp_coder/cli/commands/icoder.py` — `execute_icoder`
- `tests/icoder/test_env_setup.py`; any test asserting the exact
  `setup_icoder_environment(...)` call arguments (search `tests/` for it)

## WHAT

```python
def setup_icoder_environment(
    project_dir: Path,
    provider: str = "claude",
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> RuntimeInfo: ...
```

## HOW

Right after `effective = prepare_llm_environment(project_dir)`:

```python
if provider == "claude":
    for warning in raise_if_overridden(
        project_dir, settings_file=settings_file, env={**os.environ, **effective}
    ):
        logger.warning(warning)
```

- Before the startup probe (which swallows exceptions) and before the slow MCP checks.
- `icoder.py` already resolves `settings_file` before the call → pass
  `settings_file=settings_file`. Its `except (FileNotFoundError, RuntimeError, ...)` prints
  `Environment setup failed: <message>` and returns 1 — no change needed there.
- Docstring: document `settings_file` and `Raises: ClaudeSettingsEnvError`.

## Tests (first)

- Claude provider, guarded key in `tmp_path/.claude/settings.json` →
  `pytest.raises(ClaudeSettingsEnvError)`.
- Claude provider, guarded key only in the passed `settings_file` → raises.
- Langchain provider, same file → no raise (RuntimeInfo returned).
- Patch the slow helpers the existing tests already patch.
