# Step 2 — "Claude MCP list unreadable" `[ERR]` row

Read `pr_info/steps/summary.md` first (first row of "Output changes"). Today this situation exits 1 with no row;
after this step the same exit 1 has a visible `[ERR]` row. Exit codes do not change.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> Tests first. When Claude is the active provider, `.mcp.json` is configured and valid, and
> `parse_claude_mcp_list` returned `None`, print an `[ERR]` row in the "MCP SERVERS (via Claude Code)" section.
> No row when LangChain is active. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify.py` — the Claude-active branch of the MCP sections (`if active_provider == "claude":`)
- Tests: `tests/cli/commands/test_verify_mcp_orchestration.py` (or the file holding the Claude MCP section tests)

## WHAT

```python
_CLAUDE_MCP_UNREADABLE = Row(
    "claude mcp list", STATUS_SYMBOLS["failure"], "could not be read (run with --debug for details)"
)
```

Section title: the one `_format_claude_mcp_section(..., for_completeness=False)` returns,
`"MCP SERVERS (via Claude Code)"`.

## HOW

`parse_claude_mcp_list` already logs the cause at debug level (`utils/mcp_verification.py`); no extra logging.

## ALGORITHM

```
if active_provider == "claude":
    if claude_mcp is not None: out.section(*_format_claude_mcp_section(claude_mcp, symbols, for_completeness=False))
    else: out.section("MCP SERVERS (via Claude Code)", [_CLAUDE_MCP_UNREADABLE])
    ... LangChain section second, unchanged
else: unchanged (no row when claude_mcp is None)
```

The branch only runs when `mcp_config_resolved and mcp_config_ok is not False`, so a malformed `.mcp.json`
(parse skipped) prints no new row.

## DATA

One `Row`; no new structures.

## Tests (write first)

- Claude active, valid `.mcp.json`, `parse_claude_mcp_list` → `None`: output has the section with the `[ERR]` row; exit 1.
- LangChain active, same parse result: no "MCP SERVERS (via Claude Code" section; exit code as before.
- Claude active, malformed `.mcp.json`: no new row (MCP CONFIG `[ERR]` only); exit 1.
