# Step 3 — Copilot helper, unit tests, `test_copilot_cli_configured`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> TDD: add the unit tests to `tests/test_external_config_checks.py` first, then the helper in
> `tests/external_config_checks.py`, then add `test_copilot_cli_configured`. Run the project's
> checks, then commit once.

## WHERE

- Modify `tests/external_config_checks.py`
- Modify `tests/test_external_config_checks.py`
- Modify `tests/llm/providers/copilot/test_copilot_integration.py`

## WHAT

```python
# tests/external_config_checks.py
def missing_copilot_cli_config() -> list[str]: ...
```

```python
# tests/llm/providers/copilot/test_copilot_integration.py
@pytest.mark.copilot_cli_integration
def test_copilot_cli_configured() -> None: ...
```

## HOW

- Module-level imports: `find_executable` (`mcp_coder.utils.executable_finder`),
  `ask_copilot_cli` (`mcp_coder.llm.providers.copilot.copilot_cli`); `CalledProcessError` /
  `TimeoutExpired` come from `mcp_coder.utils.subprocess_runner` (already imported in step 2;
  never `import subprocess` — `subprocess_isolation` contract).
- Same shape as `missing_claude_cli_config` (step 2), reusing `LOGIN_PROMPT`.
  Copilot has no auth-error mapping: the failure entry carries the raw CLI stderr.
- `require_copilot_cli` (root conftest) stays unchanged.
- The check test is a module-level function (not inside `TestCopilotIntegration`).

## ALGORITHM

```
try find_executable("copilot", install_hint="")
except FileNotFoundError: return ["Copilot CLI not installed"]
with tempfile.TemporaryDirectory() as cwd:
    try ask_copilot_cli(LOGIN_PROMPT, timeout=120, cwd=cwd); return []
    except CalledProcessError as e: return [f"Copilot CLI call failed: {e.stderr or e}"]
    except TimeoutExpired: return ["Copilot CLI call timed out after 120 s"]
```

## DATA

`list[str]`, at most one entry. Check test:

```python
@pytest.mark.copilot_cli_integration
def test_copilot_cli_configured() -> None:
    """Fails, naming what is missing, when the Copilot CLI is not installed or logged in."""
    missing = missing_copilot_cli_config()
    assert not missing, "copilot_cli not configured: " + "; ".join(missing)
```

## Tests

Patch `external_config_checks.find_executable` and `external_config_checks.ask_copilot_cli`.
The tests import `CalledProcessError` / `TimeoutExpired` from
`mcp_coder.utils.subprocess_runner` (not `subprocess`):

- finder raises `FileNotFoundError` → "Copilot CLI not installed"; `ask_*` not called.
- `ask_*` returns → `[]`.
- `ask_*` raises `CalledProcessError(1, "copilot", stderr="not authenticated")` → entry
  contains `not authenticated`.
- `ask_*` raises `TimeoutExpired` → entry contains "timed out".
