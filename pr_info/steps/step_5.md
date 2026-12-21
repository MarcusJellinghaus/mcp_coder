# Step 5 — llm helper, unit tests, `test_llm_configured`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only.
> TDD: add the unit tests to `tests/test_external_config_checks.py` first, then the helper in
> `tests/external_config_checks.py`, then add `test_llm_configured`. Run the project's checks,
> then commit once.

## Precondition

Steps 1–3 are done (`missing_langchain_config`, `missing_claude_cli_config`,
`missing_copilot_cli_config` exist in `tests/external_config_checks.py`). If not, write one
line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify `tests/external_config_checks.py`
- Modify `tests/test_external_config_checks.py`
- Modify `tests/integration/test_verify_llm_integration.py`

## WHAT

```python
# tests/external_config_checks.py
def missing_llm_config() -> list[str]: ...
```

```python
# tests/integration/test_verify_llm_integration.py
@pytest.mark.llm_integration
def test_llm_configured() -> None: ...
```

## HOW

- Module-level import: `resolve_llm_method` from `mcp_coder.cli.utils`.
- Provider dispatch via a dict looked up at call time (so unit tests can patch the helpers):
  `{"claude": missing_claude_cli_config, "copilot": missing_copilot_cli_config, "langchain": missing_langchain_config}`
  — build it inside the function, not at module level.
- The check test carries `llm_integration`, so `_isolate_claude_settings` leaves the real
  Claude config in place for the `claude` provider.
- `importorskip("mlflow")` in the existing test stays.

## ALGORITHM

```
missing = [] if _installed("mlflow") else ["mlflow not installed"]
try provider, source = resolve_llm_method(None)
except ValueError as e: return missing + [str(e)]
checks = {"claude": ..., "copilot": ..., "langchain": ...}
return missing + [f"{provider} (from {source}): {m}" for m in checks[provider]()]
```

## DATA

`list[str]`; empty = configured. Check test:

```python
@pytest.mark.llm_integration
def test_llm_configured() -> None:
    """Fails, naming what is missing, when the llm group is not configured."""
    missing = missing_llm_config()
    assert not missing, "llm not configured: " + "; ".join(missing)
```

## Tests

Patch `external_config_checks._installed`, `external_config_checks.resolve_llm_method` and the
three group helpers:

- mlflow missing → entry "mlflow not installed" (plus provider result).
- `resolve_llm_method` raises `ValueError("Invalid LLM provider 'x' ...")` → entry contains
  `Invalid LLM provider`; no group helper called.
- parametrize provider `claude` / `copilot` / `langchain`: only the matching helper is called;
  its entries appear prefixed with the provider name; helper returning `[]` and mlflow
  installed → `[]`.
