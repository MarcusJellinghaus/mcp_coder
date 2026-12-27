# Step 3 — User config template and docs

See `pr_info/steps/summary.md` for context. Requires steps 1 and 2.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Implement step 3 only, test first: extend the template test, watch it fail,
> then update the `[mcp]` comment in `user_config_template.py`, its copy in
> `docs/configuration/config.md`, and the other docs listed below. Make all
> checks pass. One commit.

## WHERE

- `src/mcp_coder/utils/user_config_template.py`
- `tests/utils/test_user_config_template.py`
- `docs/configuration/config.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/README.md`

## WHAT / HOW

### Template (`user_config_template.py`, and the identical copy at `config.md` ~line 74)

```
# [mcp]
# Default MCP config file path (relative to --project-dir or absolute)
# Leave unset to use the file for your system (.mcp.macos.json / .mcp.linux.json, else .mcp.json)
# Environment variable (higher priority): MCP_CODER_MCP_CONFIG
# default_config_path = ".mcp.json"
```

Keep the `# default_config_path` line: a test checks it.

### `docs/configuration/config.md`, `[mcp]` section

- **Resolution priority:** CLI `--mcp-config` > `MCP_CODER_MCP_CONFIG` >
  `[mcp] default_config_path` > the platform file (`.mcp.macos.json` on macOS,
  `.mcp.linux.json` on Linux), if it exists > `.mcp.json`.
- Note that a platform file that exists is used even if it is broken. `verify`
  reports it as an error, and there is no fallback to `.mcp.json`.
- At the active TOML example (`default_config_path = ".mcp.json"`):
  - fix its comment to "relative to --project-dir";
  - add a sentence that setting it overrides the per-system choice;
  - add: leave `default_config_path` unset to get the file for your system.
- **Known limitation (Copilot):** Copilot always reads `.mcp.json`, whatever
  `mcp-coder` picks. On macOS and Linux, `verify` then checks the platform file
  while Copilot itself reads `.mcp.json`.

### `docs/repository-setup/claude-code.md`, "Platform-Specific Configuration" table

Replace the `mcp-coder` commands row with:

`| mcp-coder commands, including verify | the platform file; .mcp.json if it is missing — unless --mcp-config, MCP_CODER_MCP_CONFIG or [mcp] default_config_path is set |`

Keep the existing backtick formatting, and remove "(#1990 changes this)".

### `docs/repository-setup/README.md`

- Target-Repo Contracts row: replace `workspace._MCP_CONFIG_FILES` with
  `utils.mcp_config_file.mcp_config_file_name`. Keep `validate_mcp_json`.
- "**3. Test MCP integration:**": drop `--mcp-config .mcp.json` from both
  commands, so the check tests the file actually used:
  - `mcp-coder prompt "List files in src/"`
  - `mcp-coder prompt "List files in src/" --settings .claude/settings.local.json`

Leave the other examples that demonstrate `--mcp-config` unchanged.

## ALGORITHM

None (text only).

## DATA

None.

## TESTS

`tests/utils/test_user_config_template.py`: in the existing `[mcp]` template
test (the one asserting `"# default_config_path" in content`), add:

- `assert "relative to --project-dir" in content`
- `assert "relative to CWD" not in content`
- `assert "Leave unset" in content`

Slow / integration tests: none.
