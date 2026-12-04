# Step 2 — `verify` output: readiness, mlflow, python and adapters hints; deduplicated INSTALL INSTRUCTIONS

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 is already committed (`BACKEND_EXTRAS` / `BASE_EXTRA` exist in `_product.py`).
> Write the tests first (they must fail), then the implementation. Run pylint, mypy,
> pytest (unit marker filter from the summary), lint-imports and vulture; all must pass.
> Run `run_format_code`, then make exactly one commit.

## Precondition

If `src/mcp_coder/llm/providers/langchain/_product.py` has no `BACKEND_EXTRAS` or `BASE_EXTRA`,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/llm/mlflow_verify.py`
- `src/mcp_coder/cli/commands/verify_sections.py`
- `src/mcp_coder/cli/commands/verify_exit_code.py`
- `src/mcp_coder/cli/commands/verify.py`
- Tests: `tests/test_pyproject_config.py`, `tests/llm/test_mlflow_verify.py`,
  `tests/cli/commands/{test_verify,test_verify_integration,test_verify_mcp_orchestration,test_verify_install_hints}.py`

## WHAT

### `mlflow_verify.py`

```python
_MLFLOW_EXTRA = "mcp-coder[mlflow]"   # literal: this module must not import the langchain package
```
In `verify_mlflow`, the not-installed early return becomes
`result["installed"] = {"ok": False, "value": "not installed", "install_hint": f'pip install "{_MLFLOW_EXTRA}"'}`.
`overall_ok` stays `True`; no config load before the return. The row renders the hint through the
existing `_format_section` (`ok is False and "install_hint" in entry`); `mlflow_result` is not passed
to `_collect_install_hints`, so it stays out of INSTALL INSTRUCTIONS.

### `verify_sections.py`

```python
_PYTHON_EXTRA = "mcp-coder[python]"
```
- `_print_environment_section`: after the `not installed (optional)` row for a package in
  `_OPTIONAL_PACKAGES`, add `hint_row(f'-> pip install "{_PYTHON_EXTRA}"')`. (Only `mcp-tools-py`
  is optional, so no per-package mapping is needed.)
- `_print_langchain_readiness_warning`: lazily import `BACKEND_EXTRAS` from
  `...llm.providers.langchain._product` (next to the existing lazy `_provider_checks` import);
  hint becomes `f'pip install "{BACKEND_EXTRAS[backend]}" (needed for --llm-method langchain)'`.
  The `msg` text is unchanged.

### `verify_exit_code.py`

```python
def _install_instructions(hints: list[str]) -> str | None:
    """Return the INSTALL INSTRUCTIONS line for the pip hints, or None if there are none."""
```

### `verify.py`

- Replace the inline `pip_packages` block with:
  ```python
  line = verify_exit_code._install_instructions(all_hints)
  if line:
      out.section("INSTALL INSTRUCTIONS", [line])
  ```
- Skipped MCP server rows: build the two lines once, before `if active_provider == "claude":`
  inside the `if mcp_config_resolved and mcp_config_ok is not False:` block, and use the list in
  both branches (replacing the two duplicated `Row(...)` lists):
  ```python
  from ...llm.providers.langchain._product import BASE_EXTRA  # lazy, like the verification import above
  skipped_rows = [
      Row("", symbols["warning"], "server health check skipped (langchain-mcp-adapters not installed)"),
      hint_row(f'-> pip install "{BASE_EXTRA}"'),
  ]
  ```
  Add `hint_row` to the existing `...utils.verify_render` import.

## ALGORITHM (`_install_instructions`)

```
specs = dict.fromkeys(                       # ordered, de-duplicated
    h.removeprefix("pip install ") for h in hints if h.startswith("pip install")
)
if not specs: return None
return "  pip install " + " ".join(specs)
```

## DATA

- `_install_instructions` → `str | None`, e.g.
  `'  pip install "mcp-coder[langchain-ollama]" "mcp-coder[langchain-base]"'`.
- mlflow row: `{"ok": False, "value": "not installed", "install_hint": 'pip install "mcp-coder[mlflow]"'}`.

## Tests (write first)

- `tests/test_pyproject_config.py`: extend `test_install_hint_extras_exist` with `_MLFLOW_EXTRA`
  (from `mcp_coder.llm.mlflow_verify`) and `_PYTHON_EXTRA` (from
  `mcp_coder.cli.commands.verify_sections`).
- `tests/llm/test_mlflow_verify.py` (not-installed test): assert
  `result["installed"]["install_hint"] == 'pip install "mcp-coder[mlflow]"'`.
- `tests/cli/commands/test_verify.py` (ENVIRONMENT test with `mcp-tools-py` missing, ~line 367):
  assert `'-> pip install "mcp-coder[python]"'` in the output.
- `tests/cli/commands/test_verify_integration.py` (~line 459): expect
  `'-> pip install "mcp-coder[langchain-anthropic]" (needed for --llm-method langchain)'`.
  In `test_langchain_backend_warn_when_unrecognized_backend_claude_active`, replace
  `assert "-> pip install" not in output` with
  `assert "needed for --llm-method langchain" not in output`: the ENVIRONMENT `mcp-tools-py` row and
  the skipped MCP server rows now also print `-> pip install "…"` hints, so the broad check would
  depend on what is installed in the test environment.
- `tests/cli/commands/test_verify_mcp_orchestration.py`
  `test_mcp_import_error_shows_info_message`: also assert
  `'pip install "mcp-coder[langchain-base]"'` in the output.
- `tests/cli/commands/test_verify_install_hints.py`: new class `TestInstallInstructions`:
  - duplicates collapse, first-seen order kept;
  - hints not starting with `pip install` are ignored;
  - returns `None` for `[]` and for only non-pip hints.

## Done when

- `verify` names `mcp-coder[mlflow]` / `mcp-coder[python]` / `mcp-coder[langchain-base]` on the
  respective rows; INSTALL INSTRUCTIONS has no duplicates.
- All checks pass; one commit.
