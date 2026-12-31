# Summary: block the GitHub issue tools in `analyse-issue` sessions (#2030)

## Goal

The drafter and supervisor sessions see only the GitHub text mcp-coder passes to them.
The GitHub issue/PR tools are removed from both sessions on Claude, Copilot and
langchain, instead of only being forbidden by a prompt sentence.

## Design

- `prompt_llm` gets one optional parameter: `blocked_tools: Sequence[str] | None = None`,
  with full names `mcp__mcp-workspace__<tool>`. Empty or `None` = nothing blocked, and
  every provider command stays as it is today.
- `prompt_llm_stream` does not get the parameter. Streaming entry points that only
  serve it (`ask_copilot_cli_stream`, `ask_langchain_stream`) stay unchanged.
  `ask_claude_code_cli_stream` gets it, because `ask_claude_code_cli` drains it.
- Each provider translates the same names:

| Provider | How | Cannot apply the block |
|---|---|---|
| Claude | `--disallowedTools <names>`, before `--allowedTools` | not possible |
| Copilot | names converted by the existing `convert_settings_to_copilot_tools`, removed from `--available-tools` | log error + `ValueError` before the session starts |
| langchain | discovered tools filtered by `mcp__<server>__<tool>` | not possible; text mode has no tools and ignores the parameter |

- The one shared list, `BLOCKED_TOOLS`, is a static constant in
  `workflows/analyse_issue/llm.py`. A unit test compares it with
  `mcp_workspace.toolset.tool_specs` so it cannot drift.
- No new module, class or dependency. Layering is unchanged: `workflows` passes plain
  strings to `llm`.

## Decisions

- Static list, not built from mcp-workspace at runtime: the installed package can differ
  from the server the session runs.
- No wildcard blocking: it would also block `github_label_list`, and only some providers
  could apply it.
- Copilot errors are logged, because the issue comment only says
  "The LLM session failed"; the log is where the reason appears.

## Limits (accepted in the issue)

Not airtight (Python run by the session could reach GitHub); langchain git write tools
stay callable; a server not named `mcp-workspace` is not protected.

## Files

No files or folders are created outside `pr_info/`.

Modified, source:

- `src/mcp_coder/llm/interface.py` (steps 1-3)
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` (1)
- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py` (1)
- `src/mcp_coder/llm/providers/copilot/copilot_cli.py` (2)
- `src/mcp_coder/llm/providers/langchain/_entry.py` (3)
- `src/mcp_coder/llm/providers/langchain/_agent_mode.py` (3)
- `src/mcp_coder/llm/providers/langchain/agent.py` (3)
- `src/mcp_coder/workflows/analyse_issue/llm.py` (4)
- `src/mcp_coder/prompts/prompts.md` (4)

Modified, docs (4):

- `docs/processes-prompts/processes/11-automated-issue-analysis.md`
- `docs/repository-setup/claude-permissions/design-concept.md`

Modified, tests:

- `tests/llm/providers/claude/test_claude_code_cli_bash_grants.py` or
  `test_claude_code_cli.py` (1)
- `tests/llm/test_interface.py`, `test_interface_prompt_llm.py`,
  `test_interface_system_prompts.py`, `test_interface_logs_dir.py` (1; exact-call asserts)
- `tests/llm/providers/copilot/test_copilot_cli.py` (2)
- `tests/llm/test_interface_copilot.py` (2), `tests/llm/test_interface_langchain.py` (3)
- `tests/llm/providers/langchain/test_tool_build_helper.py` (3)
- `tests/workflows/analyse_issue/test_llm.py` (4)

## Steps

1. [Parameter and Claude](step_1.md)
2. [Copilot](step_2.md)
3. [langchain](step_3.md)
4. [Switch on in analyse-issue](step_4.md)

The order matters: the workflow passes the list only after all three providers apply it.
