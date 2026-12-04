# Step 1 — Move the text path to `_text.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (design, patch-target rule, move-check procedure), then implement `pr_info/steps/step_1.md`. Pure move: no change inside the moved functions. Run the move-check procedure before and after. Finish with all checks green; this step is one commit.

## Precondition

`mcp__mcp-tools-py__list_symbols("src/mcp_coder/llm/providers/langchain/__init__.py")` lists `_ask_text` and `_ask_text_stream`, and `src/mcp_coder/llm/providers/langchain/_text.py` does not exist. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/llm/providers/langchain/_text.py`
- Modified: `src/mcp_coder/llm/providers/langchain/__init__.py`, `_errors_404.py` (docstring), `.importlinter`
- Tests: every text-mode test that patches a name the text path looks up; agent-path `store_langchain_history` patches (delete).

## WHAT

Moved unchanged (same signatures):

```python
def _ask_text(question: str, config: dict[str, str | None], backend: str | None,
              session_id: str, timeout: int,
              system_messages: list[Any] | None = None) -> LLMResponseDict: ...

def _ask_text_stream(question: str, config: dict[str, str | None], backend: str | None,
                     session_id: str, timeout: int,
                     system_messages: list[Any] | None = None) -> Iterator[StreamEvent]: ...
```

## HOW

`_text.py`:
- Module docstring: one line, e.g. `"""Text-only request path of the LangChain provider."""`
- `from __future__ import annotations`
- Imports the moved code needs: `json`, `time`, `Iterator`, `datetime`, `Any`; `load_langchain_history`, `store_langchain_history` from `mcp_coder.llm.storage.session_storage`; `LLM_RESPONSE_VERSION`, `LLMResponseDict`, `StreamEvent` from `mcp_coder.llm.types`; `dialed_url` (`._config_diagnostics`); `_format_404_hint`, `_is_404_error` (`._errors_404`); `assemble_messages`, `serialize_messages` (`._messages`); `_create_chat_model`, `_handle_provider_error` (`._setup`); `_extract_usage` (`._usage`).
- `from langchain_core.messages import AIMessage` stays inside `_ask_text_stream`.

`__init__.py`:
- Add `from ._text import _ask_text, _ask_text_stream`.
- Remove imports now unused (ruff F401 decides): `json`, `store_langchain_history`, `assemble_messages`, `serialize_messages`, `_format_404_hint`, `_extract_usage`. Keep every `X as X` re-export (removed in step 3).

`.importlinter`:
- `langchain_model_layer` → `forbidden_modules`: add `mcp_coder.llm.providers.langchain._text` after `mcp_coder.llm.providers.langchain._config_source`.
- `langchain_library_isolation` → `ignore_imports`: delete `mcp_coder.llm.providers.langchain -> langchain_core` (now unmatched; see summary).

Docstrings (stale names only):
- `_errors_404.py`: "in the package ``__init__``" → "in ``_text``".
- `_usage.py`: unchanged in this step. Both of its `__init__.py` mentions give the cycle reason (the module that lazy-imports ``.agent``), which still holds for `__init__.py` until step 2 moves the agent path.

## ALGORITHM

```
probe "before" (summary: move-check procedure); record fast-suite test count
tests first: repoint text-mode patches to ._text; delete dead agent-path store patches;
    live guard: add create=True  -> run tests: red (no module _text)
move _ask_text, _ask_text_stream to _text.py (move_symbol dry run, else by hand)
fix __init__ imports, .importlinter, docstrings -> run tests: green
probe "after"; sets identical; same test count
```

### Test edits (do these first)

Find candidates with `mcp__mcp-workspace__search_files` over `tests/**/*.py`, e.g. pattern
`(providers\.langchain|\{_MOD_LC\}|\{_MOD\}|\{_PROVIDER_MOD\}|\{_PACKAGE\})\.(_create_chat_model|load_langchain_history|store_langchain_history|_handle_provider_error|_is_404_error|_format_404_hint|_extract_usage|assemble_messages|serialize_messages|dialed_url|json|time)\b`.

For each hit, classify the **test** (agent-mode = passes `mcp_config` or calls `_ask_agent*`; else text-mode):

- Text-mode → change the target to `…langchain._text.<name>` (literal string, or `f"{_TEXT}.<name>"` with `_TEXT = f"{<prefix>}._text"` added next to the file's existing prefix constant).
- Agent-mode `store_langchain_history` patches → **delete** (they replace nothing today): `test_approval_stream_bridge.py`, `test_langchain_agent_mode.py` (two of three agent ones), `test_langchain_agent_timeout.py`, `test_langchain_coverage_gaps.py` (2), `test_langchain_dialed_host.py` (2), `test_langchain_ollama_agent.py` (4), `test_langchain_provider.py` (3), `test_langchain_provider_system_messages.py` (1). Delete an `as store` binding only if nothing reads it; otherwise write one line to `pr_info/.blocked.txt` and stop.
- Exception — `test_langchain_agent_mode.py::test_agent_mode_does_not_store_history`: keep its target `"mcp_coder.llm.providers.langchain.store_langchain_history"` and add `create=True` to that `patch(...)`.
- Other agent-mode patches stay on the package (`_ask_agent*` still live there).

Files with text-mode tests (start here; the grep is authoritative): `test_langchain_404_hints.py`, `test_langchain_streaming.py`, `test_langchain_streaming_timeout.py`, `test_langchain_provider.py`, `test_langchain_provider_usage.py`, `test_langchain_provider_system_messages.py`, `test_langchain_multi_turn.py`, `test_langchain_dialed_host.py`, `test_langchain_agent_mode.py`, `test_langchain_coverage_gaps.py`, `test_approval_stream_bridge.py`.

Test imports of `_ask_text_stream` (if any) → `from mcp_coder.llm.providers.langchain._text import _ask_text_stream`.

## DATA

No data-structure changes. Return values of the moved functions are unchanged (`LLMResponseDict`; iterator of `StreamEvent`).

## Checks (all must pass)

`run_format_code`, `run_pylint_check`, `run_pytest_check` (fast markers, `-n auto`), `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`, `run_tach_check`, `run_vulture_check`, `check_file_size`. Move-check: probe sets identical, test count unchanged. If the sets differ and repointing a patch target does not fix it, write one line to `pr_info/.blocked.txt` and stop.

Commit message: `refactor(langchain): move text path to _text.py (#518)`
