# Step 2: Copilot applies `blocked_tools`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only,
> tests first. Keep the change minimal.

## WHERE

- `src/mcp_coder/llm/providers/copilot/copilot_cli.py`
- `src/mcp_coder/llm/interface.py`

`copilot_cli_streaming.py` and `build_copilot_command` stay unchanged.

## WHAT

- `ask_copilot_cli(..., blocked_tools: Sequence[str] | None = None)`
- A private helper in `copilot_cli.py`:

```python
def _remove_blocked_tools(
    available_tools: list[str], blocked_tools: Sequence[str]
) -> list[str]:
```

## HOW

- `prompt_llm` passes `blocked_tools=blocked_tools` to `ask_copilot_cli`.
- Call the helper after the settings are converted and before the command is built, only
  when `blocked_tools` is non-empty. It must also run when the settings could not be read
  (pass `[]` then), so that case raises.
- `from fnmatch import fnmatchcase`.
- Do not add `--excluded-tools` (command line length limit).
- Add the `ValueError` to the `Raises:` section of the docstring.

## ALGORITHM

```
blocked = convert_settings_to_copilot_tools(list(blocked_tools))["available_tools"]
left = [t for t in available_tools if t not in blocked]
covering = [e for e in left if any(fnmatchcase(b, e) for b in blocked)]
if not left or covering:
    logger.error(message); raise ValueError(message)
return left
```

The message names the cause (nothing usable left, or the covering entries) and points to
`permissions.allow` in `.claude/settings.local.json`. Say in the docstring why it raises:
without `--available-tools` Copilot offers every tool.

## DATA

Returns the filtered `<server>-<tool>` names. Wildcards that cover no blocked tool stay.

## TESTS

`tests/llm/providers/copilot/test_copilot_cli.py`, with a real settings file in
`tmp_path` and a mocked subprocess:

- blocked tools are missing from `--available-tools`, others remain (parametrize new and
  resumed session)
- raises `ValueError`, logs an error and runs no subprocess for: no settings file,
  unreadable JSON, no `permissions.allow`, no MCP entry, only blocked entries
- raises for `mcp__mcp-workspace__*` and `mcp__mcp-workspace__github_*`, also when exact
  entries exist
- a wildcard such as `mcp__mcp-tools-py__*` stays
- without `blocked_tools` the command is unchanged, also with no settings file

`tests/llm/test_interface_copilot.py`: `prompt_llm` passes the list through; update
exact-call asserts if any.

Slow/integration tests: none.
