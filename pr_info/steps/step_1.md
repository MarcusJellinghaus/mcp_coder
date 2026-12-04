# Step 1 — Extra specs in `_product.py`; correct hints across the langchain package

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Write the tests first (they must fail), then the implementation. Run pylint, mypy,
> pytest (unit marker filter from the summary), lint-imports and vulture; all must pass.
> Run `run_format_code`, then make exactly one commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_product.py`
- `src/mcp_coder/llm/providers/langchain/{openai,gemini,anthropic,ollama}_backend.py`
- `src/mcp_coder/llm/providers/langchain/_models.py`
- `src/mcp_coder/llm/providers/langchain/_preflight.py`
- `src/mcp_coder/llm/providers/langchain/agent.py`
- `src/mcp_coder/llm/providers/langchain/verification.py`
- `src/mcp_coder/llm/providers/langchain/_provider_checks.py`
- Tests: `tests/test_pyproject_config.py`,
  `tests/llm/providers/langchain/{test_langchain_coverage_gaps,test_langchain_verification,test_langchain_agent,test_agent_dependencies,test_langchain_models_ollama}.py`

## WHAT

### `_product.py`

```python
BACKEND_EXTRAS: dict[str, str] = {
    "openai": "mcp-coder[langchain-openai]",
    "gemini": "mcp-coder[langchain-gemini]",
    "anthropic": "mcp-coder[langchain-anthropic]",
    "ollama": "mcp-coder[langchain-ollama]",
}
BASE_EXTRA = "mcp-coder[langchain-base]"
CONFIG_SECTION = "[llm.langchain]"   # unchanged
PRODUCT_NAME = "mcp-coder"           # unchanged
```
Delete `INSTALL_HINT` and `OLLAMA_INSTALL_HINT`. Docstring: say the extra specs live here and
callers format them (`Install with: pip install "<spec>"` / `pip install "<spec>"`).

### Exception messages (`Install with: pip install "<spec>"`)

| Site | Spec |
|---|---|
| `openai_backend.py`, `gemini_backend.py`, `anthropic_backend.py`, `ollama_backend.py` module-level `except ImportError` | `BACKEND_EXTRAS["<backend>"]` |
| `_models.py`: `list_gemini_models`, `list_openai_models`, `list_anthropic_models`, `list_ollama_models` | that backend's extra |
| `_preflight._ollama_preflight` | `BACKEND_EXTRAS["ollama"]` |
| `agent._check_agent_dependencies` | `BASE_EXTRA` (message still lists the missing packages) |

`agent._assert_tool_interceptors_supported` keeps the text
`"Permission enforcement requires langchain-mcp-adapters>=0.3.0 (the installed version does not support tool_interceptors). "`
and ends with `Upgrade with: pip install --upgrade "mcp-coder[langchain-base]"` (from `BASE_EXTRA`).

`_models.py` docstrings: replace `(part of mcp-coder[langchain])` with a product-free wording,
e.g. `ImportError: If google-genai is not installed.`

### Verify rows (`install_hint: 'pip install "<spec>"'`)

- `_models._check_ollama_daemon` and `_models.check_ollama_tool_capability`: the
  `except ImportError` row gains `"install_hint": f'pip install "{BACKEND_EXTRAS["ollama"]}"'`
  (value text unchanged).
- `verification._check_mcp_adapter_packages`: both `mcp_adapters` and `langgraph` hints become
  `f'pip install "{BASE_EXTRA}"'`.
- `_provider_checks.check_provider`: `langchain_core` and `backend_package` hints.

## HOW

- Model-layer modules import `from ._product import BACKEND_EXTRAS` (and `BASE_EXTRA` where needed);
  `_product` is inside the `langchain_model_layer` contract, so no `.importlinter` change.
- `agent.py`, `verification.py`: `from ._product import BASE_EXTRA`.
- `_provider_checks.py` already imports from `._product`; extend that import.

## ALGORITHM (`_provider_checks.check_provider`)

```
extra = BACKEND_EXTRAS.get(backend or "", BASE_EXTRA)   # unknown/typo backend -> base
if not lc_core_installed:
    result["langchain_core"]["install_hint"] = f'pip install "{extra}"'
...
if backend_pkg and not pkg_installed:
    result["backend_package"]["install_hint"] = f'pip install "{extra}"'
```

## DATA

- Verify row shape unchanged: `{"ok": bool, "value": str, "install_hint"?: str}`.
- Exception type unchanged: `ImportError` (chained `from exc`).

## Tests (write first)

- `tests/test_pyproject_config.py`:
  - `test_install_hint_extras_exist`: load `[project.optional-dependencies]`; for every spec in
    `BACKEND_EXTRAS.values()` and `BASE_EXTRA`, strip `mcp-coder[` / `]` and assert the name is a
    declared extra.
  - `test_backend_extras_match_backend_packages`:
    `set(BACKEND_EXTRAS) == set(_provider_checks._BACKEND_PACKAGES)`.
- `test_langchain_coverage_gaps.py`: the three backend import-error tests match the backend's
  extra, e.g. `match=r'pip install "mcp-coder\[langchain-openai\]"'`. Also update
  `test_openai_import_error_message_mentions_langchain`: change its regex from
  `r"mcp-coder\[langchain\]"` to `r"mcp-coder\[langchain-openai\]"` (the old pattern cannot match
  the new hint).
- `test_langchain_verification.py` (`TestInstallHints`): expected hints become
  `'pip install "mcp-coder[langchain-openai]"'` (langchain_core and backend_package with backend
  `openai`) and `'pip install "mcp-coder[langchain-base]"'` (mcp_adapters, langgraph). Add
  `test_langchain_core_hint_falls_back_to_base_for_unknown_backend` (backend `"opnai"`; mock
  `_check_package_installed` side effects for langchain_core, mcp_adapters, langgraph).
- `test_langchain_agent.py` `TestCheckAgentDependencies.test_raises_when_both_missing`: also assert
  `'pip install "mcp-coder[langchain-base]"'` in the message.
- `test_agent_dependencies.py` `test_assert_interceptors_rejects_missing_support`: also assert
  `'pip install --upgrade "mcp-coder[langchain-base]"'` in the message (existing
  `langchain-mcp-adapters>=0.3.0` match stays).
- `test_langchain_models_ollama.py`: `test_import_error_when_sdk_not_installed` matches
  `mcp-coder\[langchain-ollama\]`; add one test each for `_check_ollama_daemon` and
  `check_ollama_tool_capability` with `sys.modules["ollama"] = None` asserting
  `row["install_hint"] == 'pip install "mcp-coder[langchain-ollama]"'`.

## Done when

- `_product.py` no longer defines `INSTALL_HINT` / `OLLAMA_INSTALL_HINT`, and nothing under
  `src/mcp_coder/llm/providers/langchain/` or `tests/` imports them. Out of scope: the unrelated
  `_INSTALL_HINT` in `src/mcp_coder/cli/commands/verify_jenkins.py` stays unchanged.
- No `pip install <raw-package>` left in the langchain package.
- All checks pass; one commit.
