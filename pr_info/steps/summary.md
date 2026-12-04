# Summary — #838 Optional extras: correct install hints, document import patterns

## Goal

Missing optional extras (`mlflow`, `langchain-base`, `langchain-{openai,gemini,anthropic,ollama}`,
`python`) must never break mcp-coder, and every message about a missing extra must name the
**right extra** — not a raw PyPI package, not the generic `mcp-coder[langchain]`, not nothing.
Close the remaining import-linter gap, remove dead truststore guards, and document the import
patterns.

## Architectural / design changes

1. **Single source of extra specs: `llm/providers/langchain/_product.py`.**
   It is the one file the agent-workbench copy replaces, so product names stay there.
   - New: `BACKEND_EXTRAS: dict[str, str]` (backend → `mcp-coder[langchain-<backend>]`) and
     `BASE_EXTRA = "mcp-coder[langchain-base]"`.
   - Removed: `INSTALL_HINT`, `OLLAMA_INSTALL_HINT`.
   - `_product.py` holds the **spec only**; callers format it:
     - exceptions: `Install with: pip install "<spec>"` (the adapter version check uses
       `Upgrade with: pip install --upgrade "<spec>"`);
     - verify rows (`install_hint` key or a hint row): `pip install "<spec>"`.
   - Double quotes so the command also works in `cmd.exe`.
2. **Which extra a hint names:**
   - backend modules, `_models.py`, `_preflight.py`, `backend_package` row → that backend's extra;
   - `langchain_core` row → configured backend's extra if known, else `BASE_EXTRA`;
   - agent dependency check, adapter version check, `verification.py` agent rows,
     skipped MCP server rows in `verify.py` → `BASE_EXTRA`;
   - mlflow missing → literal `mcp-coder[mlflow]` (constant in `llm/mlflow_verify.py`, which must
     not depend on the langchain package);
   - `mcp-tools-py` missing → literal `mcp-coder[python]` (constant in `cli/commands/verify_sections.py`).
   The mlflow and python hints show on their rows only, never in INSTALL INSTRUCTIONS.
3. **INSTALL INSTRUCTIONS deduplicated.** The joining logic moves out of `execute_verify` into a
   pure helper `_install_instructions()` in `verify_exit_code.py` (next to `_collect_install_hints`).
4. **truststore treated as the core dependency it is.** No `try/except ImportError` around it; the
   import stays inside the function (tests patch `sys.modules["truststore"]`).
   `_truststore_available()` is deleted; the verify SSL row and the diagnostics line report
   truststore unconditionally.
5. **import-linter completes the langchain boundary:** `langchain_ollama`, `ollama`, `google` are
   pinned to `mcp_coder.llm.providers.langchain`. This is what replaces a minimal-install CI job.
6. **Documented import patterns** in `docs/configuration/optional-dependencies.md`; the deployed
   `.claude/knowledge_base/python.md` rule is qualified for declared optional extras.

No new modules, no shared `raise_missing_optional` helper, no custom lint rule.

## Files modified

```
src/mcp_coder/llm/providers/langchain/
    _product.py               # step 1: BACKEND_EXTRAS, BASE_EXTRA; drop INSTALL_HINT(s)
    openai_backend.py         # step 1
    gemini_backend.py         # step 1
    anthropic_backend.py      # step 1
    ollama_backend.py         # step 1
    _models.py                # step 1: hints, ollama probe install_hint, docstrings
    _preflight.py             # step 1
    agent.py                  # step 1
    verification.py           # step 1
    _provider_checks.py       # step 1
    _http.py                  # step 3: truststore guard
    _exceptions.py            # step 3: drop _truststore_available
src/mcp_coder/llm/mlflow_verify.py              # step 2: _MLFLOW_EXTRA + install_hint
src/mcp_coder/cli/commands/verify_sections.py   # step 2: readiness hint, _PYTHON_EXTRA; step 3: SSL row
src/mcp_coder/cli/commands/verify.py            # step 2: adapters hint, use _install_instructions
src/mcp_coder/cli/commands/verify_exit_code.py  # step 2: _install_instructions()
src/mcp_coder/utils/ssl_setup.py                # step 3
.importlinter                                   # step 3: truststore comment; step 4: new pins
docs/configuration/optional-dependencies.md     # step 5
docs/architecture/architecture.md               # step 5
.claude/knowledge_base/python.md                # step 5

tests/test_pyproject_config.py                                   # steps 1, 2
tests/llm/providers/langchain/test_langchain_coverage_gaps.py    # step 1
tests/llm/providers/langchain/test_langchain_verification.py     # step 1
tests/llm/providers/langchain/test_langchain_agent.py            # step 1
tests/llm/providers/langchain/test_agent_dependencies.py         # step 1
tests/llm/providers/langchain/test_langchain_models_ollama.py    # step 1
tests/llm/test_mlflow_verify.py                                  # step 2
tests/cli/commands/test_verify.py                                # step 2
tests/cli/commands/test_verify_integration.py                    # step 2
tests/cli/commands/test_verify_mcp_orchestration.py              # step 2
tests/cli/commands/test_verify_install_hints.py                  # step 2
tests/utils/test_ssl_setup.py                                    # step 3
tests/llm/providers/langchain/test_langchain_http.py             # step 3
tests/cli/commands/test_verify_sections_config.py                # step 3
tests/llm/providers/langchain/test_langchain_diagnostics.py      # step 3
```

No files are created (apart from these plan files) and none are deleted.

## Steps

1. Extra specs in `_product.py`; correct hints across the langchain package.
2. `verify` output: readiness warning, mlflow / python / adapters hints, deduplicated INSTALL INSTRUCTIONS.
3. Remove the truststore `ImportError` guards.
4. import-linter: pin `langchain_ollama`, `ollama`, `google`.
5. Docs: import patterns, stale lines, `python.md`.

## Checks for every step

`mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`,
`mcp__mcp-tools-py__run_pytest_check` with
`extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`,
plus `run_lint_imports_check` and `run_vulture_check`; `run_deptry_check` in the last step.
Run `mcp__mcp-tools-py__run_format_code` before committing.
