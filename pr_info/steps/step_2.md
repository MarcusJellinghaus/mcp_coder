# Step 2 — Move the agent path to `_agent_mode.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (design, patch-target rule, move-check procedure), then implement `pr_info/steps/step_2.md`. Pure move: no change inside the moved code; the thread/queue bridge and its timeouts stay byte-identical. Run the move-check procedure before and after. Finish with all checks green; this step is one commit.

## Precondition

`src/mcp_coder/llm/providers/langchain/_text.py` exists (step 1 done), and `list_symbols` on `__init__.py` lists `_AGENT_OVERALL_TIMEOUT`, `_ask_agent`, `_INTERNAL_DONE_KEYS`, `_strip_internal_done_keys`, `_ask_agent_stream`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/llm/providers/langchain/_agent_mode.py`
- Modified: `__init__.py`, `_config_diagnostics.py` (docstring), `_messages.py` (docstring), `_usage.py` (docstring), `.importlinter`
- Tests: agent-mode patches of names the agent path looks up; the live store guard; `TestImportCycle` in `test_langchain_resolve_target.py`.

## WHAT

Moved unchanged, in their current order:

```python
# Agent streaming timeout constants (seconds)
_AGENT_OVERALL_TIMEOUT = 3600  # 60 minutes

def _ask_agent(question: str, config: dict[str, str | None], session_id: str,
               mcp_config: str, env_vars: dict[str, str] | None = None,
               timeout: int = 30,
               system_messages: list[Any] | None = None) -> LLMResponseDict: ...

_INTERNAL_DONE_KEYS = ("messages", "stats")   # with its #: comment

def _strip_internal_done_keys(event: StreamEvent) -> StreamEvent: ...

def _ask_agent_stream(question: str, config: dict[str, str | None], session_id: str,
                      mcp_config: str, env_vars: dict[str, str] | None = None,
                      timeout: int = 30, tools: list[Any] | None = None,
                      system_messages: list[Any] | None = None,
                      approval_bridge: ApprovalBridge | None = None,
                      ) -> Iterator[StreamEvent]: ...
```

## HOW

`_agent_mode.py`:
- Module docstring: one line, e.g. `"""Agent (MCP tool) request path of the LangChain provider."""`
- `from __future__ import annotations`
- Plain module imports `asyncio`, `queue`, `threading`, `time` (tests patch `_agent_mode.queue.Queue` / `_agent_mode.threading.Thread`); `Iterator`, `datetime`, `Any`; `load_langchain_history` (session_storage); `LLM_RESPONSE_VERSION`, `LLMResponseDict`, `StreamEvent` (`mcp_coder.llm.types`); `dialed_url` (`._config_diagnostics`); `_ollama_preflight` (`._preflight`); `_create_chat_model`, `_handle_provider_error` (`._setup`); `ApprovalBridge` (`.approval_bridge`).
- `from .agent import ...` stays inside `_ask_agent` / `_ask_agent_stream`.

`__init__.py`:
- Add `from ._agent_mode import _ask_agent, _ask_agent_stream`.
- Remove imports now unused (ruff F401 decides): `asyncio`, `queue`, `threading`, `time`, `datetime`, `load_langchain_history`, `LLM_RESPONSE_VERSION`, `dialed_url`, `_ollama_preflight`. Keep `ApprovalBridge` (annotation of `ask_langchain_stream`) and every `X as X` re-export.

`.importlinter`: `langchain_model_layer` → `forbidden_modules`: add `mcp_coder.llm.providers.langchain._agent_mode` after `._text`.

Docstrings (stale names only, plus the intended `_messages.py` wording fix below):
- `_config_diagnostics.py` line 18: "The package ``__init__`` imports :func:`dialed_url`" → "``_text`` and ``_agent_mode`` import :func:`dialed_url`".
- `_messages.py`: lines 4–6 become "``_agent_mode.py`` lazy-imports ``.agent`` to break an import cycle, so the helpers used by ``_text`` and ``agent`` cannot live in ``_agent_mode.py`` — they live here instead, where neither side can reintroduce the cycle."; "(matching the style in ``__init__.py`` / ``agent.py``)" → "(matching the style in ``_text.py`` / ``agent.py``)". This wording fix is intended, not just a name swap: after the move, `assemble_messages` / `serialize_messages` are used by `_text` and `agent`, not by `_agent_mode`, so "both modules" would no longer be accurate.
- `_usage.py` (cycle reason, deferred from step 1): "lives outside ``__init__.py``" → "lives outside ``_agent_mode.py``"; "between ``langchain/__init__.py`` and ``agent.py``" → "between ``langchain/_agent_mode.py`` and ``agent.py``". Same mapping as the `_messages.py` cycle wording: `_agent_mode` is the module that lazy-imports `.agent`, and `_text` does not import `.agent`.

## ALGORITHM

```
probe "before"; record fast-suite test count
tests first: repoint agent-mode patches to ._agent_mode; live guard -> ._agent_mode, create=True;
    TestImportCycle -> _text           -> run tests: red (no module _agent_mode)
move the five top-level statements to _agent_mode.py (move_symbol dry run, else by hand)
fix __init__ imports, .importlinter, docstrings -> run tests: green
probe "after"; sets identical; same test count
```

### Test edits (do these first)

Search `tests/**/*.py` with, e.g.,
`(providers\.langchain|\{_MOD_LC\}|\{_MOD\}|\{_PROVIDER_MOD\})\.(_create_chat_model|load_langchain_history|_AGENT_OVERALL_TIMEOUT|queue|threading|time|asyncio|_ollama_preflight|_handle_provider_error|dialed_url|_strip_internal_done_keys|_INTERNAL_DONE_KEYS)\b`.

- Agent-mode tests (pass `mcp_config` or call `_ask_agent*`) → `…langchain._agent_mode.<name>` (literal, or `f"{_AGENT_MODE}.<name>"` with `_AGENT_MODE = f"{<prefix>}._agent_mode"` next to the existing prefix constant).
- Text-mode targets were already moved in step 1; do not touch `.agent.*`, `._models.*`, `._setup.*`, `._errors_404.*` targets.
- `test_langchain_agent_mode.py::test_agent_mode_does_not_store_history`: target → `"mcp_coder.llm.providers.langchain._agent_mode.store_langchain_history"`, keep `create=True`.
- `test_langchain_resolve_target.py::TestImportCycle::test_package_imports_from_scratch`: keep the `sys.modules` purge on `_PACKAGE`; import `f"{_PACKAGE}._text"` instead of `_PACKAGE` and assert `.dialed_url is not None` on that module (the package no longer has `dialed_url`).
- Files with agent-mode tests (start here; grep is authoritative): `test_langchain_agent_mode.py`, `test_langchain_agent_timeout.py`, `test_langchain_agent_stream_history.py`, `test_langchain_ollama_agent.py`, `test_approval_stream_bridge.py`, `test_approval_integration.py`, `test_langchain_streaming.py`, `test_langchain_dialed_host.py`, `test_langchain_provider.py`, `test_langchain_provider_system_messages.py`, `test_langchain_multi_turn.py`, `test_langchain_coverage_gaps.py`.
- `_load_langchain_config` / `require_langchain_history` patches stay on the package until step 3.

## DATA

No data-structure changes. `_INTERNAL_DONE_KEYS` stays `("messages", "stats")`; return values unchanged.

## Checks (all must pass)

`run_format_code`, `run_pylint_check`, `run_pytest_check` (fast markers, `-n auto`), `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`, `run_tach_check`, `run_vulture_check`, `check_file_size`. Move-check: probe sets identical, test count unchanged. If the sets differ and repointing a patch target does not fix it, write one line to `pr_info/.blocked.txt` and stop.

Commit message: `refactor(langchain): move agent path to _agent_mode.py (#518)`
