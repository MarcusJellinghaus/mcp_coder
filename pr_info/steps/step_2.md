# Step 2 — Claude helper, unit tests, `test_claude_cli_configured`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> TDD: add the unit tests to `tests/test_external_config_checks.py` first, then the helper in
> `tests/external_config_checks.py`, then add `test_claude_cli_configured`. Run the project's
> checks, then commit once.

## WHERE

- Modify `tests/external_config_checks.py`
- Modify `tests/test_external_config_checks.py`
- Modify `tests/llm/providers/claude/test_claude_integration.py`

## WHAT

```python
# tests/external_config_checks.py
LOGIN_PROMPT = "Reply with OK"

def missing_claude_cli_config() -> list[str]: ...
```

```python
# tests/llm/providers/claude/test_claude_integration.py
@pytest.mark.claude_cli_integration
def test_claude_cli_configured() -> None: ...
```

## HOW

- Module-level imports in `external_config_checks.py`:
  `find_claude_executable` (`mcp_coder.llm.providers.claude.claude_executable_finder`),
  `ask_claude_code_cli` (`mcp_coder.llm.providers.claude.claude_code_cli`),
  `LLMAuthError` (`mcp_coder.llm.types`), `CalledProcessError`, `TimeoutExpired`
  (from `mcp_coder.utils.subprocess_runner`, as `claude_code_cli.py` and `copilot_cli.py` do —
  never `import subprocess`: it breaks the `subprocess_isolation` import-linter contract,
  which covers `tests`), `tempfile`.
- The check test must carry `claude_cli_integration`: the autouse `_isolate_claude_settings`
  (root conftest) then leaves the real `CLAUDE_CONFIG_DIR` in place.
- `require_claude_cli` (root conftest) stays unchanged.

## ALGORITHM

```
try find_claude_executable()
except FileNotFoundError as e: return [f"Claude CLI not installed: {e}"]
with tempfile.TemporaryDirectory() as cwd:
    try ask_claude_code_cli(LOGIN_PROMPT, timeout=60, cwd=cwd); return []
    except LLMAuthError as e: return [f"Claude CLI not logged in: {e}"]
    except CalledProcessError as e: return [f"Claude CLI call failed: {e.stderr or e}"]
    except TimeoutExpired: return ["Claude CLI call timed out after 60 s"]
```

## DATA

`list[str]`, at most one entry. Check test:

```python
@pytest.mark.claude_cli_integration
def test_claude_cli_configured() -> None:
    """Fails, naming what is missing, when the Claude CLI is not installed or logged in."""
    missing = missing_claude_cli_config()
    assert not missing, "claude_cli not configured: " + "; ".join(missing)
```

## Tests

Patch `external_config_checks.find_claude_executable` and
`external_config_checks.ask_claude_code_cli`. The tests import `CalledProcessError` /
`TimeoutExpired` from `mcp_coder.utils.subprocess_runner` (not `subprocess`):

- finder raises `FileNotFoundError` → one entry containing "not installed"; `ask_*` not called.
- `ask_*` returns a response → `[]`; it was called with a `cwd` other than the current directory.
- `ask_*` raises `LLMAuthError("Run `claude`, then `/login`. ...")` → entry contains `/login`.
- `ask_*` raises `CalledProcessError(1, "claude", stderr="boom")` → entry contains `boom`.
- `ask_*` raises `TimeoutExpired("claude", 60)` → entry contains "timed out".
