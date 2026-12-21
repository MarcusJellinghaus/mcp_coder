# Step 1 — Config key `[vscodeclaude] extra_mcp_config`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Make all
project checks pass and produce exactly one commit.

## WHERE

- `src/mcp_coder/utils/user_config_schema.py`
- `src/mcp_coder/utils/user_config_template.py`
- `tests/utils/test_user_config_schema.py`
- `tests/utils/test_user_config_template.py`
- `docs/configuration/config.md`

## WHAT

- Schema: in `_CONFIG_SCHEMA["vscodeclaude"]` add
  `"extra_mcp_config": FieldDef(str),` with no `env_var`, not `required`, not `readable`.
- Template: in the `[vscodeclaude]` block of the template string, after
  `# max_sessions = 3`, add
  `# extra_mcp_config = "~/.claude.json"  # interactive sessions only; extra MCP servers`.

## Tests (write first)

`tests/utils/test_user_config_schema.py`:
- `_get_field_def("vscodeclaude", "extra_mcp_config")` returns a `FieldDef` with
  `field_type is str` and `required is False`.
- A config file with `[vscodeclaude]\nworkspace_base = "/tmp"\nextra_mcp_config = 3\n`
  → `get_config_values([("vscodeclaude", "extra_mcp_config", None)])` raises
  `ValueError` matching `expected str.*got int`. Follow the pattern of the
  existing `test_string_in_int_field_raises_valueerror`.
- A string value is returned unchanged.

`tests/utils/test_user_config_template.py`, same pattern as
`test_create_default_config_has_traffic_log`:
- The content has a line starting with `# extra_mcp_config = "~/.claude.json"`,
  placed after the `[vscodeclaude]` header line.
- In the parsed TOML, `"extra_mcp_config" not in config["vscodeclaude"]`.

## Docs

`docs/configuration/config.md`:
- In the template excerpt (the `[vscodeclaude]` block near the end of
  `## Configuration Template`), add the same commented line as the template.
- Add a `### [vscodeclaude]` section under `## Configuration Sections`, before
  `### [mcp]`, with a field table:

| Field | Type | Description |
|-------|------|-------------|
| `workspace_base` | string | Folder in which session folders are created. Required. |
| `max_sessions` | integer | Maximum number of concurrent sessions. Default 3. |
| `extra_mcp_config` | string | Optional. A second MCP config file passed to interactive `claude` launches of vscodeclaude sessions, after the repo's MCP file and before `--strict-mcp-config`. `~` and env vars are expanded; the result must be absolute. Recommended: `~/.claude.json` (reuses your user-scope servers). Not passed to headless steps or to sessions on an untrusted issue body. Read at session start; a missing or malformed file, or a server name also defined in the repo MCP file, stops the session with an error. |

Link to `../coordinator-vscodeclaude.md` for details.

## DATA

No runtime data changes; schema entry only.
