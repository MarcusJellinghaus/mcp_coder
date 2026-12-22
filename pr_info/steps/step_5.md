# Step 5 — `discover_tools()` shared by `run_agent_stream` and `MCPManager`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only.
> Add the async `discover_tools()` to `_mcp_tools.py` with its unit tests, then use it
> in `run_agent_stream` and `MCPManager._connect_and_discover`. Remove
> `MCPManager._client` and the `__aexit__` block in `close()`. Move the
> `_convert_server_tools` patch targets. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_mcp_tools.py` — new `discover_tools`; module docstring
- `src/mcp_coder/llm/providers/langchain/agent.py` — tool loading in `run_agent_stream`
- `src/mcp_coder/llm/providers/langchain/mcp_manager.py`
- `tests/llm/providers/langchain/test_mcp_tools.py` (new)
- `tests/llm/providers/langchain/test_tool_build_helper.py`
- `tests/llm/test_mcp_manager.py`

## WHAT

```python
ServerTools = tuple[str, list[tuple[Any, Any]]]   # (server_name, [(raw_tool, lc_tool), ...])

async def discover_tools(
    server_config: dict[str, dict[str, object]],
    tool_interceptors: list[Any] | None = None,
) -> list[ServerTools]:
    """Connect to every configured MCP server and convert its tools.

    Raises:
        LLMMCPLaunchError: If a server's executable is missing or not permitted.
    """
```

## HOW

- `discover_tools` imports `MultiServerMCPClient` lazily (tests patch
  `langchain_mcp_adapters.client.MultiServerMCPClient`). It imports `LLMMCPLaunchError`
  from `._exceptions`. It always calls
  `_convert_server_tools(raw, connection, server_name, tool_interceptors)` with four
  positional arguments. Move the comment that explains why `get_tools()` is not used
  (schema sanitization) from `agent.py` into `discover_tools`.
- `run_agent_stream`, `tools is None` branch:
  ```python
  server_config = _load_mcp_server_config(mcp_config_path, env_vars)
  servers = await discover_tools(server_config)
  all_tools = [lc for _name, pairs in servers for _raw, lc in pairs]
  ```
  `_load_mcp_server_config` is still imported into `agent.py` and called there (tests
  patch it there). Discovery stays where it is: inside the generator, before the `try`
  that yields `error` events. Remove the imports `agent.py` no longer uses
  (`_convert_server_tools`, `_format_launch_error`, `LLMMCPLaunchError`, `cast` if
  unused). Before removing one, search `tests/` for imports or patches of it through
  `agent`; any that exist move to `_mcp_tools`.
- `MCPManager._connect_and_discover`:
  ```python
  servers = await discover_tools(self._server_config, self._tool_interceptors)
  for server_name, pairs in servers:
      for raw_tool, lc_tool in pairs: stamp mcp_canonical_name from raw_tool.name; append
      tool_counts[server_name] = len(pairs)
  ```
  Keep the stamping comment. Remove `self._client` (in `__init__`, in the `except` of
  `tools()`, and the whole `if self._client is not None` block in `close()`). Remove the
  `_convert_server_tools` import from `mcp_manager.py`.
- `_mcp_tools.py` module docstring: drop the sentence saying `agent.py` re-exports its
  names. Say that the module loads the config, converts tools and discovers them for
  `run_agent_stream` and `MCPManager`. Update `_convert_server_tools`'s docstring to name
  `discover_tools` as its caller.

## ALGORITHM (discover_tools)

```
client = MultiServerMCPClient(cast(Any, server_config)); servers = []
for name, connection in client.connections.items():
    try: async with client.session(name) as s: raw = (await s.list_tools()).tools
         lc = _convert_server_tools(raw, connection, name, tool_interceptors)
    except (FileNotFoundError, PermissionError) as exc:
         raise LLMMCPLaunchError(_format_launch_error(name, server_config[name].get("command"), exc)) from exc
    servers.append((name, list(zip(raw, lc, strict=True))))
return servers
```

## DATA

`list[tuple[str, list[tuple[raw_tool, lc_tool]]]]`, in server order and tool order. No
stamping: only `MCPManager` stamps `mcp_canonical_name`, so tools from the
`run_agent_stream` path stay unstamped.

## TESTS

- `tests/llm/providers/langchain/test_mcp_tools.py` (new; the test file of `_mcp_tools.py`), with the mocked client
  shape already used in `test_tool_build_helper.py`:
  - two servers → names and pairs in order; the raw tool is paired with its converted tool
  - interceptors are forwarded as the 4th positional argument; `None` by default
  - `FileNotFoundError` / `PermissionError` from `client.session` →
    `LLMMCPLaunchError` naming the server and command, with `__cause__` set
  - returned tools carry no `mcp_canonical_name`
- `tests/llm/providers/langchain/test_tool_build_helper.py`:
  - `_HELPER_IN_AGENT` and `_HELPER_IN_MANAGER` both become
    `"mcp_coder.llm.providers.langchain._mcp_tools._convert_server_tools"`.
  - `test_run_agent_stream_inline_loader_passes_no_interceptors`: replace
    `len(mock_helper.call_args.args) == 3` with `mock_helper.call_args.args[3] is None`
    (the issue allows this change). Keep the `"tool_interceptors" not in kwargs` check.
- `tests/llm/test_mcp_manager.py`, new: a client whose session raises
  `FileNotFoundError` → `manager.tools()` raises `LLMMCPLaunchError`, and the next call
  retries.
- The existing tests in `test_langchain_agent_run.py` (`TestRunAgentLaunchErrorWrap`)
  and `test_mcp_manager.py` stay unchanged and must pass.
- Slow or integration tests: none.

## Done when

Tool discovery for the agent exists once, `MCPManager` has no `_client`, and
`verification._check_servers` is unchanged.
