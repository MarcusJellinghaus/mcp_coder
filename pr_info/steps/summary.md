# Summary — #1892: redesign stream printing and the langchain agent stream (C901 ≤ 15), fix two output bugs

## Goal

Five functions in `src/mcp_coder/llm` reach ruff `C901` ≤ 15 and lose their
`# noqa: C901  # complexity baseline, #1892`:

| Function | File | Today | How |
|---|---|---|---|
| `print_stream_event` | `llm/formatting/formatters.py` | 23 | replaced by printer classes (step 1) |
| `run_agent_stream` | `llm/providers/langchain/agent.py` | 32 | `discover_tools`, `EventTranslator`, done builders (steps 5, 6, 9) |
| `_ask_agent_stream` | `llm/providers/langchain/_agent_mode.py` | 21 | `TurnClock`, `stream_in_thread` (steps 7, 8) |
| `check_provider` | `llm/providers/langchain/_provider_checks.py` | 16 | extract function (step 10) |
| `ResponseAssembler.add` | `llm/types.py` | 16 | extract function (step 11) |

Two output bugs are fixed, each in its own commit with a test that fails before the fix:

- **Bug 1:** `rendered` prints `└ done` for a tool result with `is_error: True` (step 2).
- **Bug 2:** langchain text mode prints the Python repr of block content (step 3); agent
  mode drops bare strings inside a content list (step 4).

Out of scope: the Claude/Copilot CLI providers (#1844 section C). Existing garbled
session histories are not repaired.

## Architectural / design changes

### Printing: one printer per output format

`print_stream_event(event, fmt, file, err_file)` is removed — no wrapper stays.
`make_stream_printer(fmt, file=None, err_file=None)` returns one printer for the whole
run, and the caller calls `printer.print(event)` for every event.

```
make_stream_printer("rendered") -> RenderedPrinter   (keeps one StreamEventRenderer)
make_stream_printer("text")     -> TextPrinter
make_stream_printer("ndjson")   -> NdjsonPrinter
make_stream_printer("json-raw") -> JsonRawPrinter
make_stream_printer(<unknown>)  -> TextPrinter
```

- The printers are small `@dataclass` classes with a `print(event)` method, and a
  `StreamPrinter` `Protocol` gives them a common type. There is no base class.
- `RenderedPrinter` keeps its renderer for the whole run, so each `tool_result` is paired
  with its `tool_use_start`. Today a new renderer is created for every event, so a result
  is never paired and the duration is never known. From step 2 the footer comes from
  `format_tool_compressed`, the same as in iCoder: `└ done (2 lines, 120ms)`, or
  `└ error` on failure.
- On `done`, `RenderedPrinter` calls `cleanup_pending()` and discards the result. Claude
  tool results don't reach the stream (#1538), so cancelled tools must not be printed.

### Text extraction: one helper

`_messages.text_parts(content) -> Iterator[str]`, a generator (the module still imports
nothing from its package):

- a `str` is yielded whole, even when it is empty;
- a list yields its non-empty text blocks and bare strings, in order; other block types
  (thinking, tool_use) and text blocks without `text` are left out.
- callers that need the whole text use `"".join(text_parts(...))`; the agent stream
  iterates it, so earlier parts are sent before a later block fails.

Its users are `_ask_text`, `_ask_text_stream`, `_summarize_messages` and the agent
stream's `on_chat_model_stream` branch. The tool output text in `on_tool_end` keeps its
own rules and does not use the helper.

### Agent stream: four parts with one job each

| Part | Module | Job |
|---|---|---|
| `discover_tools()` | `_mcp_tools.py` (existing) | connect to the MCP servers and return `[(server_name, [(raw_tool, lc_tool), ...])]`; used by `run_agent_stream` and `MCPManager` |
| `EventTranslator` | `_agent_events.py` (new) | langgraph event → `StreamEvent`s (a generator); collects `text`, `usage`, `final_messages`, `terminal_seen` |
| `TurnClock` | `_turn_clock.py` (new) | time arithmetic only: approval pause window, inactivity re-wait decision, overall timeout; `now` is injectable |
| `stream_in_thread()` | `_thread_stream.py` (new) | runs an async event stream in a daemon thread and yields its events; owns queue, thread, cancel event, `attach()`/`detach()`, join, both timeouts and the held error |

The new modules are glue, not model layer: they are added to the
`langchain_model_layer` contract's `forbidden_modules` and to the module list in
`docs/architecture/architecture.md`.

After the redesign, the two agent functions only connect the parts:

```
run_agent_stream(...)                       # async generator, signature unchanged
  tools = given tools, or flatten(await discover_tools(_load_mcp_server_config(...)))
  translator = EventTranslator()
  try: for each langgraph event:
         cancel set? -> break
         yield raw_line
         for ev in translator.translate(event): yield ev
  except: NodeCancelledError -> CancelledError; else yield error, raise
  yield _done_with_history(...) or _done_without_history(...)

_ask_agent_stream(...)                      # sync generator, signature unchanged
  checks, chat model, history
  yield from stream_in_thread(make_stream, inactivity_timeout=timeout,
                              overall_timeout=_AGENT_OVERALL_TIMEOUT,
                              approval_bridge=..., on_error=<_handle_provider_error>)
```

- `MCPManager` keeps its tool counts, interceptors, name stamping (`mcp_canonical_name`
  from the raw MCP name) and retry after a failure. It loses `_client` and the
  `__aexit__` call in `close()`, which did nothing because the installed adapter's
  `__aexit__` always raises `NotImplementedError`. It now also raises the readable
  `LLMMCPLaunchError`.
- The blocking agent path (`run_agent`, a drainer with `asyncio.wait_for`) stays
  separate from the streaming path, as decision 4 of the issue requires.
- `verification._check_servers` keeps its own loop and is not touched.

### Plain splits (extract function, behaviour unchanged)

- `check_provider` → `_package_rows`, `_override_rows`, `_ollama_rows`; rows are added
  in the same order as today.
- `ResponseAssembler.add` → `_add_done`.

## Visible behaviour changes (all others unchanged)

1. The `rendered` tool footer: `└ done (N lines[, truncated][, Nms])` / `└ error`. This
   also affects Copilot, whose results usually carry no duration.
2. langchain text mode returns, prints and stores plain text for block content;
   streaming emits one `text_delta` per non-empty text part of a list and nothing for a
   list without text. Agent mode keeps bare strings in a content list.
3. iCoder shows `LLMMCPLaunchError` when an MCP server fails to launch.

## Files

### Created

| File | Step |
|---|---|
| `src/mcp_coder/llm/providers/langchain/_agent_events.py` | 6 |
| `src/mcp_coder/llm/providers/langchain/_turn_clock.py` | 7 |
| `src/mcp_coder/llm/providers/langchain/_thread_stream.py` | 8 |
| `tests/llm/providers/langchain/test_discover_tools.py` | 5 |
| `tests/llm/providers/langchain/test_agent_events.py` | 6 |
| `tests/llm/providers/langchain/test_turn_clock.py` | 7 |
| `tests/llm/providers/langchain/test_thread_stream.py` | 8 |

### Modified

| File | Steps |
|---|---|
| `src/mcp_coder/llm/formatting/formatters.py` | 1, 2 |
| `src/mcp_coder/llm/formatting/__init__.py` | 1 |
| `src/mcp_coder/cli/commands/prompt.py` | 1 |
| `src/mcp_coder/llm/providers/langchain/_messages.py` | 3 |
| `src/mcp_coder/llm/providers/langchain/_text.py` | 3 |
| `src/mcp_coder/llm/providers/langchain/agent.py` | 4, 5, 6, 9 |
| `src/mcp_coder/llm/providers/langchain/_mcp_tools.py` | 5 |
| `src/mcp_coder/llm/providers/langchain/mcp_manager.py` | 5 |
| `src/mcp_coder/llm/providers/langchain/_agent_mode.py` | 7, 8 |
| `src/mcp_coder/llm/providers/langchain/approval_bridge.py` (docstring) | 8 |
| `src/mcp_coder/icoder/permissions/approval.py` (docstring) | 8 |
| `src/mcp_coder/icoder/services/llm_service.py` (docstring) | 8 |
| `src/mcp_coder/llm/providers/langchain/_provider_checks.py` | 10 |
| `src/mcp_coder/llm/types.py` | 11 |
| `.importlinter` (`langchain_model_layer` `forbidden_modules`) | 6, 7, 8 |
| `docs/architecture/architecture.md` (langchain module list) | 6, 7, 8 |
| `tests/llm/formatting/test_formatters.py` | 1, 2 |
| `tests/cli/commands/test_prompt_streaming.py` (docstring mentions the old name) | 1 |
| `tests/llm/providers/langchain/test_langchain_messages.py` (`text_parts` tests) | 3 |
| `tests/llm/providers/langchain/test_langchain_streaming.py` | 3 |
| `tests/llm/providers/langchain/test_langchain_agent.py` | 4 |
| `tests/llm/providers/langchain/test_tool_build_helper.py` | 5 |
| `tests/llm/test_mcp_manager.py` | 5 |
| `tests/llm/providers/langchain/test_langchain_agent_streaming.py` | 6 |
| `tests/llm/providers/langchain/test_langchain_streaming_agent.py` | 8 |
| `tests/llm/providers/langchain/test_langchain_agent_timeout.py` (patch targets) | 8 |
| `tests/llm/providers/langchain/test_langchain_ollama_agent.py` (patch targets) | 8 |
| `tests/llm/providers/langchain/test_langchain_provider_checks.py` (row-order test) | 10 |
| `tests/llm/test_types.py` (only if the `bool` `cost_usd` case is uncovered) | 11 |

## Rules that apply to every step

- One commit per step: tests + implementation, all checks green.
- Remove each `noqa: C901` in the step that brings its function to 15 or below. After
  steps 6 and 7, remove the noqa tentatively and check: if the function already passes,
  the noqa goes in that step. Add no new `noqa: C901`.
- Test assertions change only where the issue allows it: patch targets of moved names,
  calls of `print_stream_event`, the old `rendered` footer, and the
  `_convert_server_tools` argument count in `test_tool_build_helper.py`.
- Comments that explain why the code is ordered as it is move with their code.
- Docstrings and comments say what the code does and why, never which issue changed it.
- Keep every file under the file-size limit (750 lines).
