# Summary — #1990 Pick the MCP config file by operating system when none is given

## Goal

When no MCP config is given (`--mcp-config`, `MCP_CODER_MCP_CONFIG`,
`[mcp] default_config_path`), `resolve_mcp_config_path` today auto-detects only
`.mcp.json`. On macOS and Linux it must first try the platform file
(`.mcp.macos.json` / `.mcp.linux.json`), then fall back to `.mcp.json`. That way
`mcp-coder` commands, including `verify`, use the same file as `claude.sh` and
VSCodeClaude.

New resolution order:

1. `--mcp-config` (strict), `MCP_CODER_MCP_CONFIG`, `[mcp] default_config_path` (lenient): unchanged
2. **New:** the platform file for the current system, if it exists
3. `.mcp.json`

Windows, and repos with only `.mcp.json`, behave as today.

## Architectural / design changes

- **One shared OS → file-name mapping.** New leaf module
  `mcp_coder/utils/mcp_config_file.py` with `mcp_config_file_name() -> str`
  (`Windows → .mcp.json`, `Darwin → .mcp.macos.json`, `Linux → .mcp.linux.json`,
  unknown → `.mcp.json`). It lives in `utils/` because `workflows/` may not import
  `cli/` (layered architecture contract). It replaces
  `workflows/vscodeclaude/workspace._MCP_CONFIG_FILES` and the two duplicated
  `.get(platform.system(), ".mcp.json")` lookups.
- **The helper calls `platform.system()` through `import platform`**, at call
  time. Existing tests patch `...workspace.platform.system` /
  `...startup_script.platform.system`. Those patch the shared `platform` module
  object, so they still reach the helper. `workspace.py` and `startup_script.py`
  keep `import platform` for their error texts and Windows checks.
- **Resolver auto-detect becomes a two-candidate loop.**
  `dict.fromkeys((mcp_config_file_name(), ".mcp.json"))` removes the duplicate
  on Windows. The first existing file wins. A broken platform file is still
  chosen: the resolver only checks existence, and `verify` reports it as an
  error. There is no fallback to `.mcp.json` in that case.
- **VSCodeClaude stays strict.** It shares only the mapping, not the fallback.
- **`verify` names the checked file.** The MCP CONFIG row label is the file name
  of the resolved path, not the fixed `.mcp.json`. Hints and help text say "the
  MCP config file".
- **No new abstractions, config keys, or CLI flags.** `_MCP_CONFIG_HELP` and
  `format_mcp_unavailable_message` stay unchanged.

## Files

Created:

- `src/mcp_coder/utils/mcp_config_file.py`

Modified (code):

- `src/mcp_coder/cli/utils.py` — `resolve_mcp_config_path` auto-detect, docstring, debug message
- `src/mcp_coder/workflows/vscodeclaude/workspace.py` — drop `_MCP_CONFIG_FILES`, use helper
- `src/mcp_coder/workflows/vscodeclaude/startup_script.py` — use helper
- `src/mcp_coder/cli/commands/verify/mcp.py` — row label = file name
- `src/mcp_coder/cli/commands/verify/llm_test.py` — two hints
- `src/mcp_coder/cli/commands/verify/command.py` — `--mcp-config` help text
- `src/mcp_coder/utils/user_config_template.py` — `[mcp]` comment

Modified (tests):

- `tests/utils/test_mcp_config_file.py` (new) — parametrized test of `mcp_config_file_name()`
- `tests/cli/test_resolver_utils.py` — parametrized platform-file class
- `tests/cli/commands/verify/test_command_mcp.py` — shown file name
- `tests/utils/test_user_config_template.py` — `[mcp]` comment wording

Modified (docs):

- `docs/configuration/config.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/README.md`

## Steps

1. Shared mapping helper, platform-file auto-detect in the resolver, VSCodeClaude switch-over.
2. `verify` shows the checked file name; hints and help text.
3. User config template and docs.

## Out of scope

- `mcp-coder commit auto` (passes no config on purpose).
- Copilot (always reads `.mcp.json`); only documented as a known limitation.
- Jenkins command templates: not changed; they pass `--mcp-config .mcp.json`.
- The Linux test template: not changed, but its behaviour changes.
  `mcp-coder verify` and the first `mcp-coder prompt` pass no `--mcp-config`,
  so they switch to `.mcp.linux.json`. The second `prompt` and both direct
  `claude` calls still pass `.mcp.json`, so one test run uses two files. This
  is accepted (see the issue).
- Jenkins on Linux/macOS (MarcusJellinghaus/AutoRunner#4).
