# Step 3 — Move the entry points to `_entry.py`; reduce `__init__` to the public API

## LLM prompt

> Read `pr_info/steps/summary.md` (design, patch-target rule, move-check procedure), then implement `pr_info/steps/step_3.md`. Pure move: no change inside the moved functions (the duplicated backend check stays duplicated until step 4). Run the move-check procedure before and after. Finish with all checks green; this step is one commit.

## Precondition

`_text.py` and `_agent_mode.py` exist (steps 1–2 done), and `list_symbols` on `__init__.py` lists `_resolve_session_id`, `ask_langchain`, `ask_langchain_stream`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/llm/providers/langchain/_entry.py`
- Modified: `__init__.py`, `src/mcp_coder/cli/commands/verify_sections.py`, `_setup.py` (docstring), `.importlinter`
- Tests: `tests/llm/providers/langchain/conftest.py`, the langchain test package, `tests/llm/providers/test_langchain_session_guard.py`, `tests/cli/commands/test_prompt.py`, `test_verify_exit_codes.py`, `test_verify_integration.py`.

## WHAT

Moved unchanged, in their current order (`_resolve_session_id`, `ask_langchain`, `ask_langchain_stream`):

```python
def _resolve_session_id(session_id: str | None) -> str: ...

def ask_langchain(question: str, session_id: str | None = None, timeout: int = 30,
                  mcp_config: str | None = None, env_vars: dict[str, str] | None = None,
                  system_prompt: str | None = None,
                  project_prompt: str | None = None) -> LLMResponseDict: ...

def ask_langchain_stream(question: str, session_id: str | None = None, timeout: int = 600,
                         mcp_config: str | None = None, env_vars: dict[str, str] | None = None,
                         tools: list[Any] | None = None, system_prompt: str | None = None,
                         project_prompt: str | None = None,
                         approval_bridge: ApprovalBridge | None = None,
                         ) -> Iterator[StreamEvent]: ...
```

Final `__init__.py` (docstring unchanged):

```python
"""LangChain provider package.
...existing docstring...
"""

from ._entry import ask_langchain, ask_langchain_stream

__all__ = ["ask_langchain", "ask_langchain_stream"]
```

## HOW

`_entry.py`:
- Module docstring: one line, e.g. `"""Entry points of the LangChain provider: session resolution and mode routing."""`
- `from __future__ import annotations`
- Imports: `uuid`, `Iterator`, `Any`; `require_langchain_history` (session_storage); `LLMResponseDict`, `StreamEvent` (`mcp_coder.llm.types`); `_ask_agent`, `_ask_agent_stream` (`._agent_mode`); `_load_langchain_config` (`._config_source`); `_build_system_messages` (`._setup`); `_ask_text`, `_ask_text_stream` (`._text`); `ApprovalBridge` (`.approval_bridge`).

`__init__.py`: delete everything except the docstring; drop the comment about re-exports for patches together with all `X as X` re-exports; add the import and `__all__` above.

`verify_sections.py` line ~360: `from ...llm.providers.langchain import _load_langchain_config` → `from ...llm.providers.langchain._config_source import _load_langchain_config` (still inside the function).

`.importlinter`: `langchain_model_layer` → `forbidden_modules`: add `mcp_coder.llm.providers.langchain._entry` after `._agent_mode`.

`_setup.py` docstring: "(the package ``__init__``, which re-exports these names, and ``_config_diagnostics``)" → "(``_entry``, ``_text``, ``_agent_mode`` and ``_config_diagnostics``)".

## ALGORITHM

```
probe "before"; record fast-suite test count
tests first: repoint entry patches to ._entry; _LC_CONFIG -> ._config_source;
    private-name test imports -> defining modules  -> run tests: red (no module _entry)
move the three functions to _entry.py; reduce __init__; edit verify_sections
.importlinter, _setup docstring -> run tests: green
probe "after"; sets identical; same test count
```

### Test edits (do these first)

Patch targets:
- `…langchain._load_langchain_config`, `…langchain.require_langchain_history`, and any `…langchain._build_system_messages` / `._resolve_session_id` / `._ask_text*` / `._ask_agent*` / `.uuid` patch → `…langchain._entry.<name>`. Includes the `skip_langchain_history_guard` fixture in `tests/llm/providers/langchain/conftest.py`, the `configured_backend` fixture in `tests/llm/providers/test_langchain_session_guard.py`, and `@patch` at `tests/cli/commands/test_prompt.py:170`. Where a file has a prefix constant, add `_ENTRY = f"{<prefix>}._entry"`.
- `tests/cli/commands/test_verify_exit_codes.py` and `test_verify_integration.py`: they patch what `verify_sections` imports lazily → `_LC_CONFIG = "mcp_coder.llm.providers.langchain._config_source"` (the `f"{_LC_CONFIG}._load_langchain_config"` uses then resolve correctly). Check `_LC_CONFIG` is used for nothing else in those files first.
- Search for leftovers with pattern `(providers\.langchain|\{_MOD_LC\}|\{_MOD\}|\{_PROVIDER_MOD\}|\{_PACKAGE\}|\{_LC_CONFIG\})\.[a-z_A-Z]+` and confirm every remaining target names a submodule (`._text`, `._agent_mode`, `._entry`, `.agent`, `._models`, `._setup`, …) or `ask_langchain*`.

Test imports of private names (~36), from `mcp_coder.llm.providers.langchain` to the defining module:

| Name | New module |
|---|---|
| `_create_chat_model`, `_handle_provider_error`, `_build_system_messages` | `mcp_coder.llm.providers.langchain._setup` |
| `_is_404_error` | `…._errors_404` |
| `_load_langchain_config` | `…._config_source` |
| `_resolve_session_id` | `…._entry` |
| `_ask_agent`, `_ask_agent_stream` | `…._agent_mode` |
| `_ask_text_stream` | `…._text` |

Known sites: `test_langchain_session_guard.py:19` (split: `_resolve_session_id` from `_entry`; `ask_langchain`, `ask_langchain_stream` stay on the package), `test_langchain_404_hints.py`, `test_langchain_contract.py`, `test_langchain_dialed_host.py`, `test_langchain_exceptions.py`, `test_langchain_integration.py`, `test_langchain_provider_system_messages.py`, `test_langchain_agent_stream_history.py`, `test_langchain_agent_timeout.py`, `test_langchain_ollama_agent.py`, `test_langchain_streaming_timeout.py`, `test_langchain_provider.py`, `test_approval_stream_bridge.py`, `test_approval_integration.py` (some may already be done by `move_symbol` in steps 1–2). Imports of `ask_langchain` / `ask_langchain_stream` from the package stay.

## DATA

`__all__: list[str] = ["ask_langchain", "ask_langchain_stream"]`. No other data changes.

## Checks (all must pass)

`run_format_code`, `run_pylint_check`, `run_pytest_check` (fast markers, `-n auto`), `run_mypy_check` (confirms `llm/interface.py`'s import resolves through `__all__`), `run_ruff_check`, `run_lint_imports_check`, `run_tach_check`, `run_vulture_check`, `check_file_size`. Move-check: probe sets identical, test count unchanged. If the sets differ and repointing a patch target does not fix it, write one line to `pr_info/.blocked.txt` and stop.

Commit message: `refactor(langchain): move entry points to _entry.py, thin package __init__ (#518)`
