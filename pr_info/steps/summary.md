# Summary — Issue #299: Single source for the Claude env defaults

## Goal

Define the two Claude environment defaults that mcp-coder sets — `MCP_TIMEOUT`
(`30000` ms) and `DISABLE_AUTOUPDATER` (`1`) — once, in
`src/mcp_coder/llm/claude_settings.py`, and make every other place in `src/`
read them from there.

## Architectural / design changes

- **Single source of truth:** `mcp_coder.llm.claude_settings` holds
  `MCP_TIMEOUT_MS = "30000"` (exists) and `DISABLE_AUTOUPDATER_DEFAULT = "1"`
  (new). Consumers:
  - `llm/env.py` (`prepare_llm_environment`) — *defaults* both vars, a value
    already in the parent environment wins.
  - `workflows/vscodeclaude/session_setup.py` — *pins* `MCP_TIMEOUT`
    (overwrites), because vscodeclaude starts `claude` interactively without
    `prepare_llm_environment`. Its local copy of the constant is deleted.
  - `cli/commands/coordinator/command_templates.py` — inserts both values into
    the shell/batch templates at definition time.
- **Values enter templates at definition time**, by concatenation or by an
  f-string line in builders that are already f-strings — never through a new
  `{placeholder}`. All `.format()` call sites stay unchanged. Inserted values
  are digit strings, so they cannot break `str.format()`.
- **`MCP_TIMEOUT` export only where needed:** kept in the 2 test-command
  templates (`DEFAULT_TEST_COMMAND`, `DEFAULT_TEST_COMMAND_WINDOWS`), which call
  `claude` with MCP servers directly. Removed from the 14 workflow templates,
  which only run `claude --version`; their LLM runs get `MCP_TIMEOUT` from
  `prepare_llm_environment`. A Python comment next to the test templates
  explains this (the rendered scripts do not change).
  - Intended behaviour change: an `MCP_TIMEOUT` already set on a Jenkins agent
    now wins for workflow runs.
- **`DISABLE_AUTOUPDATER` export stays in all templates**, same position; only
  the value comes from the constant.
- Layering: `cli → llm` and `workflows → llm` are already allowed by tach and
  import-linter. No new modules, no new dependencies.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/llm/claude_settings.py` | add `DISABLE_AUTOUPDATER_DEFAULT` |
| `src/mcp_coder/llm/env.py` | use both constants; docstring names the constants |
| `src/mcp_coder/workflows/vscodeclaude/session_setup.py` | import `MCP_TIMEOUT_MS`, delete local copy |
| `src/mcp_coder/cli/commands/coordinator/command_templates.py` | values from constants; `MCP_TIMEOUT` export only in test-command templates |
| `tests/cli/commands/coordinator/test_command_templates.py` | rewrite/rename the fix-conflict `MCP_TIMEOUT` test |
| `tests/cli/commands/coordinator/test_command_templates_setup.py` | re-anchor the Windows version-order test on `set DISABLE_AUTOUPDATER=…` |
| `docs/environments/environments.md` | "Set by" column of the two rows |

No files are created in `src/` or `tests/`. A temporary render probe lives in
`.scratch/` during step 2 and is deleted at the end of that step.

Unchanged on purpose: `tests/llm/test_env.py` and
`tests/workflows/vscodeclaude/test_session_setup_env.py` keep the literals
`"30000"` / `"1"` as value pins.

## Out of scope

Root launcher scripts (`claude.bat`, `claude.sh`, `claude_local.*`,
`icoder_local.bat`), the shell copy of the test script in
`docs/configuration/config.md`, the `claude --version` / `set
DISABLE_AUTOUPDATER` order in `DEFAULT_TEST_COMMAND_WINDOWS`, and
`DISABLE_AUTOUPDATER` in vscodeclaude sessions.

## Steps

1. `step_1.md` — single source in `claude_settings.py` (`DISABLE_AUTOUPDATER_DEFAULT` added), used by `env.py` and `session_setup.py` (local `MCP_TIMEOUT_MS` copy deleted).
2. `step_2.md` — `command_templates.py` uses the constants; `MCP_TIMEOUT` export only in test-command templates; tests; render comparison.
3. `step_3.md` — `docs/environments/environments.md`; acceptance greps.
