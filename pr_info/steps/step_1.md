# Step 1: `blocked_tools` on `prompt_llm`, applied by Claude

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only,
> tests first. Keep the change minimal.

## WHERE

- `src/mcp_coder/llm/interface.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py`

## WHAT

Add `blocked_tools: Sequence[str] | None = None` to:

- `prompt_llm(...)`
- `ask_claude_code_cli(...)`
- `ask_claude_code_cli_stream(...)`
- `build_cli_command(...)`

Not to `prompt_llm_stream`.

## HOW

`prompt_llm` -> `ask_claude_code_cli` -> `ask_claude_code_cli_stream` ->
`build_cli_command`, always as a keyword argument. Document the parameter in each
docstring; in `prompt_llm` say it holds full `mcp__<server>__<tool>` names.

## ALGORITHM

In `build_cli_command`, after the system prompt flags and before the `bash_grants` block:

```
if blocked_tools:
    command.extend(["--disallowedTools", *blocked_tools])
```

Comment why: both flags are variadic, and `--allowedTools` values stay last.

## DATA

`build_cli_command` returns the same `list[str]`; unchanged without blocked tools.

## TESTS

Write/change:

- `tests/llm/providers/claude/` (next to the `bash_grants` command tests):
  - `None` and `[]` give the same command as today
  - blocked names follow `--disallowedTools`, on a new and a resumed session
    (parametrize `session_id`)
  - with `bash_grants`, the command still ends with `--allowedTools <grants>`
  - `ask_claude_code_cli(blocked_tools=...)` reaches the subprocess command
- `tests/llm/test_interface.py`, `test_interface_prompt_llm.py`,
  `test_interface_system_prompts.py`, `test_interface_logs_dir.py`: add
  `blocked_tools=None` to the exact `ask_claude_code_cli` asserts (not to the stream
  asserts).
- One `prompt_llm` test that passes a list through to `ask_claude_code_cli`.

Slow/integration tests: none.
