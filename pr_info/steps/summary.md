# Summary — #518 refactor: move langchain provider logic out of `__init__.py`

## Goal

`src/mcp_coder/llm/providers/langchain/__init__.py` (608 lines) still holds the provider's request logic. Move it, unchanged, into three private submodules and reduce `__init__` to the package's public API. Pure move — no behaviour change — plus one explicitly allowed follow-up: merge the duplicated "backend not configured" check.

Rules: `.claude/knowledge_base/refactoring_principles.md` and `docs/processes-prompts/refactoring-guide.md`.

## Architectural / design changes

### Module layout

| Module | Contents after the refactor |
|---|---|
| `_text.py` (new) | `_ask_text`, `_ask_text_stream` — text-only path |
| `_agent_mode.py` (new) | `_AGENT_OVERALL_TIMEOUT` (with its comment), `_ask_agent`, `_INTERNAL_DONE_KEYS`, `_strip_internal_done_keys`, `_ask_agent_stream` — agent path incl. the thread/queue bridge |
| `_entry.py` (new) | `_resolve_session_id`, `ask_langchain`, `ask_langchain_stream`; after step 4 also `_require_backend` |
| `__init__.py` | docstring, `from ._entry import ask_langchain, ask_langchain_stream`, `__all__` |

### Import graph (no new module-level cycles)

```
__init__ ──> _entry ──> _text ───────> _setup, _errors_404, _messages, _usage, _config_diagnostics, session_storage
                   └──> _agent_mode ─> _setup, _preflight, _config_diagnostics, session_storage, approval_bridge
                   │                   └─ (lazy, inside functions) .agent
                   └──> _config_source, _setup, approval_bridge, session_storage
```

- Nothing imports the package `__init__` for private names any more; it only re-exports the public API (`llm/interface.py` imports `ask_langchain` / `ask_langchain_stream`). `__all__` is required because mypy strict does not treat a plain `from ._entry import x` as a re-export.
- `.agent` stays a lazy import inside `_ask_agent` / `_ask_agent_stream`.
- langchain library imports stay inside functions (`AIMessage` in `_ask_text_stream`), so the package still imports without langchain installed.
- `_agent_mode` keeps plain `import queue` / `import threading` because tests patch `<module>.queue.Queue` and `<module>.threading.Thread`.
- `cli/commands/verify_sections.py` lazily imports `_load_langchain_config` from `._config_source` (as `verification.py` already does) instead of from the package.

### Patch targets follow the lookup site

`unittest.mock.patch` must target the module whose globals the code reads. After the move:

| Name looked up by | Patch at |
|---|---|
| text path (`_create_chat_model`, `load_langchain_history`, `store_langchain_history`, …) | `…langchain._text.<name>` |
| agent path (`_create_chat_model`, `load_langchain_history`, `_AGENT_OVERALL_TIMEOUT`, `queue.Queue`, `threading.Thread`, …) | `…langchain._agent_mode.<name>` |
| entry points (`_load_langchain_config`, `require_langchain_history`, `_build_system_messages`) | `…langchain._entry.<name>` |
| `verify_sections` (lazy import) | `…langchain._config_source._load_langchain_config` |

Classify each patch by the **test**, not the file: agent-mode = passes `mcp_config` or calls `_ask_agent*`; everything else is text-mode. Because `__init__` no longer re-exports private names, a stale patch target fails loudly with `AttributeError`.

Test-side private imports move to the defining module: `_create_chat_model`, `_handle_provider_error`, `_build_system_messages` → `_setup`; `_is_404_error` → `_errors_404`; `_load_langchain_config` → `_config_source`; `_resolve_session_id` → `_entry`; `_ask_agent`, `_ask_agent_stream` → `_agent_mode`; `_ask_text_stream` → `_text`.

### Import contracts

- `.importlinter` `langchain_model_layer`: add `_text`, `_agent_mode`, `_entry` to `forbidden_modules` (next to `agent` / `_config_source`), each in the step that creates the module. The ancestors contract covered this code only while it lived in `__init__`.
- `.importlinter` `langchain_library_isolation`: delete the ignore line `mcp_coder.llm.providers.langchain -> langchain_core`. Its only match is the lazy `AIMessage` import that moves to `_text` in step 1; import-linter's `unmatched_ignore_imports_alerting` defaults to `error`, so the dead line would fail lint-imports. `mcp_coder.llm.providers.langchain.** -> langchain_core` already covers `_text`.

### Backend check (step 4)

`ask_langchain` and `ask_langchain_stream` repeat the same `if not backend: raise ValueError(...)` block. Step 4 replaces both with one helper `_require_backend(config) -> str` in `_entry.py`. `ask_langchain_stream` keeps raising lazily (on the first `next()`) because the call stays inside the generator body.

## Decisions taken for the plan

- **Order text → agent → entry → backend merge**, each step one commit, all checks green. `_entry` cannot go first: it would have to import the paths from `__init__`.
- **In each move step remove the `__init__` imports the step makes unused** (ruff `F401` is the gate). `X as X` re-exports are not flagged by F401; they stay until step 3 removes all of them.
- **Dead `store_langchain_history` patches on the agent path are deleted in step 1** (the agent path never looks that name up). The live guard `test_langchain_agent_mode.py::test_agent_mode_does_not_store_history` keeps its target with `create=True` in step 1 (`_ask_agent` still lives in `__init__`), and moves to `…._agent_mode.store_langchain_history` with `create=True` in step 2.
- **Tests are repointed, not reorganised.** No test file is renamed or moved; `tests/llm/providers/test_langchain_session_guard.py` stays outside `langchain/`.
- **Prefix constants:** keep the existing ones (`_MOD_LC`, `_MOD`, `_PROVIDER_MOD`, `_PACKAGE`, `_LC_CONFIG`) because they also build unchanged targets (`.agent.*`, `._models.*`, `._errors_404.*`, `._setup`). In files that already use a prefix constant, add new ones beside it: `_TEXT = f"{<prefix>}._text"`, `_AGENT_MODE = f"{<prefix>}._agent_mode"`, `_ENTRY = f"{<prefix>}._entry"` (≤ 11 characters; `test_langchain_streaming.py` is close to the 750-line limit). Files that use literal strings keep literal strings. If a name already exists in a file, check it is not shadowed.
- **Move tooling:** try `mcp__mcp-tools-py__move_symbol` with `dry_run=True` first; if its result would change anything inside the moved functions (hoisted lazy imports, rewritten bodies), move the whole top-level statements by hand instead. It may update test imports of moved symbols on its own; that is fine.

## Move-check procedure (used in steps 1–3)

A green test run does not prove a pure move: a mock that resolves but replaces nothing passes silently. Each move step therefore runs this before and after its edits:

1. Temporarily make `_create_chat_model` in `src/mcp_coder/llm/providers/langchain/_setup.py` start with `raise RuntimeError("issue-518 probe")`.
2. Run
   `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-rf", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration", "tests/llm", "tests/cli/commands", "tests/icoder"])`.
   Save the sorted `FAILED …` test ids to `.scratch/issue_518_probe_before.txt` (before the step's edits) or `.scratch/issue_518_probe_after.txt` (after). If the output is cut, run the three directories separately.
3. Revert the probe line; `mcp__mcp-workspace__git(command="diff", pathspec=["src/mcp_coder/llm/providers/langchain/_setup.py"])` must be empty.
4. The two sets must be identical. Then delete both `.scratch/issue_518_probe_*.txt` files.

Also record the full fast-suite test count before the step; it must be the same after (step 4 adds exactly one test).

## Files created or modified

**Created**
- `src/mcp_coder/llm/providers/langchain/_text.py`
- `src/mcp_coder/llm/providers/langchain/_agent_mode.py`
- `src/mcp_coder/llm/providers/langchain/_entry.py`

**Modified — source / config**
- `src/mcp_coder/llm/providers/langchain/__init__.py`
- `src/mcp_coder/cli/commands/verify_sections.py`
- `src/mcp_coder/llm/providers/langchain/_setup.py`, `_errors_404.py`, `_config_diagnostics.py`, `_messages.py`, `_usage.py` (docstrings: stale names only)
- `.importlinter`

**Modified — tests (patch targets / imports only, plus one new test in step 4)**
- `tests/llm/providers/langchain/conftest.py`
- `tests/llm/providers/langchain/test_approval_integration.py`
- `tests/llm/providers/langchain/test_approval_stream_bridge.py`
- `tests/llm/providers/langchain/test_langchain_404_hints.py`
- `tests/llm/providers/langchain/test_langchain_agent_mode.py`
- `tests/llm/providers/langchain/test_langchain_agent_stream_history.py`
- `tests/llm/providers/langchain/test_langchain_agent_timeout.py`
- `tests/llm/providers/langchain/test_langchain_contract.py`
- `tests/llm/providers/langchain/test_langchain_coverage_gaps.py`
- `tests/llm/providers/langchain/test_langchain_dialed_host.py`
- `tests/llm/providers/langchain/test_langchain_exceptions.py`
- `tests/llm/providers/langchain/test_langchain_integration.py`
- `tests/llm/providers/langchain/test_langchain_multi_turn.py`
- `tests/llm/providers/langchain/test_langchain_ollama_agent.py`
- `tests/llm/providers/langchain/test_langchain_provider.py`
- `tests/llm/providers/langchain/test_langchain_provider_system_messages.py`
- `tests/llm/providers/langchain/test_langchain_provider_usage.py`
- `tests/llm/providers/langchain/test_langchain_resolve_target.py`
- `tests/llm/providers/langchain/test_langchain_streaming.py`
- `tests/llm/providers/langchain/test_langchain_streaming_timeout.py`
- `tests/llm/providers/test_langchain_session_guard.py`
- `tests/cli/commands/test_prompt.py`
- `tests/cli/commands/test_verify_exit_codes.py`
- `tests/cli/commands/test_verify_integration.py`

This list comes from searches; the per-step grep is authoritative. Unchanged: `ask_langchain*` patches in `tests/llm/test_interface_*.py` and `tests/icoder/test_icoder_permission_wiring.py`; `tests/workflow_utils/test_failure_reason_auth.py` (imports the `_exceptions` submodule, which still works).

## Steps

1. `step_1.md` — text path → `_text.py`
2. `step_2.md` — agent path → `_agent_mode.py`
3. `step_3.md` — entry points → `_entry.py`; `__init__` reduced to the public API
4. `step_4.md` — merge the duplicated backend check into `_require_backend`

## Out of scope

Behaviour or timeout changes in the agent streaming bridge; splitting `agent.py` or other submodules; renaming or reorganising the langchain test files.
