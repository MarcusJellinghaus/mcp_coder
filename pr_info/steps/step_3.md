# Step 3: langchain applies `blocked_tools`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only,
> tests first. Keep the change minimal.

## WHERE

- `src/mcp_coder/llm/interface.py`
- `src/mcp_coder/llm/providers/langchain/_entry.py`
- `src/mcp_coder/llm/providers/langchain/_agent_mode.py`
- `src/mcp_coder/llm/providers/langchain/agent.py`

## WHAT

Add `blocked_tools: Sequence[str] | None = None` to `ask_langchain`, `_ask_agent`,
`run_agent` and `run_agent_stream`.

Not to `ask_langchain_stream` or `_ask_agent_stream`.

## HOW

`prompt_llm` -> `ask_langchain` -> `_ask_agent` -> `run_agent` -> `run_agent_stream`.
The text-mode branch of `ask_langchain` ignores it and must not raise. Document that
`run_agent_stream` filters only the tools it discovers itself (pre-built `tools` are
passed by the streaming path only, which has no block).

## ALGORITHM

In the discovery branch of `run_agent_stream`:

```
blocked = set(blocked_tools or ())
all_tools = [
    lc for name, pairs in servers for raw, lc in pairs
    if f"mcp__{name}__{raw.name}" not in blocked
]
```

Use the raw MCP tool name, not `lc.name`.

## DATA

The list given to `create_react_agent` lacks the blocked tools.

## TESTS

- `tests/llm/providers/langchain/test_tool_build_helper.py` (it has the mock MCP client
  helpers):
  - `create_react_agent` does not receive a blocked tool of server `mcp-workspace`; this
    test calls `run_agent`, not `run_agent_stream`, so it covers the hand-off on the
    non-streaming path `analyse-issue` uses
  - the same tool name on another server stays
  - without `blocked_tools` all tools arrive
- `tests/llm/test_interface_langchain.py`:
  - `prompt_llm` passes the list to `ask_langchain`; update exact-call asserts if any
  - `ask_langchain` with `mcp_config` passes it down to `run_agent` on a new and a
    resumed session (mock at the closest existing boundary)
  - text mode with `blocked_tools` answers without raising

Slow/integration tests: none.
