# Summary — #1234 vscodeclaude: extra user-level MCP config for interactive sessions

## Goal

Sessions started by the hub / vscodeclaude run
`claude --mcp-config <repo file> --strict-mcp-config`. Strict mode hides
user-scope MCP servers (e.g. `obsidian-wiki` in `~/.claude.json`). Keep strict
mode, and let the user name **one extra MCP config file** that only the
**interactive** `claude` launches of trusted sessions receive.

```toml
[vscodeclaude]
extra_mcp_config = "~/.claude.json"   # interactive sessions only
```

Unset (default) → argv identical to today.

## Architectural / design changes

- **New optional user-config key** `[vscodeclaude] extra_mcp_config` (str),
  added to the schema, the config template (commented) and the docs. Global
  only, no per-repo override, no env-var override.
- **Read at session start, not at launch.** `session_setup.run_session` reads the
  key when the session starts, so a reused spec (dirty reopen, hub Show
  fallback, manual folder open, failed regeneration on restart) always sees the
  current config. **No `SessionSpec` field.** A broken value never blocks the
  hub's launch cycle; it only stops the one session at start.
- **One check function** `_extra_mcp_config(spec, cwd) -> str | None` in
  `session_setup`:
  - expands `~` and env vars (unknown vars stay literal);
  - raises `ValueError` for a relative path, a missing / unreadable / malformed
    file (via the existing `load_mcp_server_names`), or a server name defined in
    both the repo MCP file and the extra file;
  - prints a warning when the extra file defines no servers, and the session
    continues;
  - skips the shared-name check when the repo MCP file can't be read;
  - returns `None` when the key is unset, the session starts no Claude, or the
    issue body is untrusted.
  `run_session` catches `ValueError` once: it prints `ERROR: ...`, pauses, and
  Claude is not started. This also covers a broken `config.toml`, because
  `get_config_values` raises `ValueError` too.
- **Shared skip rule** `_starts_claude(spec)`, extracted from
  `_claude_settings_ok` and reused by the new check.
- **Argv:** `build_claude_argv(spec, *, prompt=None, session_id=None,
  extra_mcp_config=None)` emits
  `claude --mcp-config <repo> [<extra>] --strict-mcp-config [--resume id] [prompt]`,
  one `--mcp-config` followed by both paths (the form `claude.sh` uses since
  #1939). The extra path is dropped inside `build_claude_argv` when
  `spec.untrusted_body` is set; that also covers the intervention branch,
  which calls it bare.
- **Threading:** `orchestrate(spec, cwd, env, *, extra_mcp_config=None)` passes
  the path to all four `build_claude_argv` calls. `build_step_argv` (headless
  `mcp-coder prompt` steps) is unchanged: automated runs stay on the repo MCP
  file alone.
- **Test isolation:** an autouse fixture in the vscodeclaude test `conftest.py`
  patches `session_setup.get_config_values` to return `None`, so a developer's
  real key never leaks into argv-equality tests.
- **Import layering:** `workflows` may import from `llm`, so
  `workflows.vscodeclaude.session_setup` importing
  `llm.providers.claude.claude_mcp_guard.load_mcp_server_names` breaks no
  contract. `session_setup` imports `utils.user_config` directly, not
  `vscodeclaude/config.py`, to keep the launcher's imports light.
- **`.claude/CLAUDE.md`** gets one line: automated runs have no wiki, and its
  absence is not an MCP outage.

## Files created / modified

| File | Change |
|------|--------|
| `src/mcp_coder/utils/user_config_schema.py` | add `extra_mcp_config: FieldDef(str)` to `vscodeclaude` |
| `src/mcp_coder/utils/user_config_template.py` | commented `# extra_mcp_config = ...` line |
| `src/mcp_coder/workflows/vscodeclaude/session_setup.py` | `build_claude_argv` / `orchestrate` kwarg; `_starts_claude`; `_extra_mcp_config`; `run_session` wiring |
| `tests/utils/test_user_config_schema.py` | key + type validation |
| `tests/utils/test_user_config_template.py` | commented line present, inactive when parsed |
| `tests/workflows/vscodeclaude/conftest.py` | autouse fixture isolating the user config |
| `tests/workflows/vscodeclaude/test_session_setup_env.py` | argv shapes with / without extra path |
| `tests/workflows/vscodeclaude/test_session_setup_untrusted.py` | untrusted argv unchanged with extra path |
| `tests/workflows/vscodeclaude/test_session_setup_flow.py` | orchestrate threading |
| `tests/workflows/vscodeclaude/test_session_setup_extra_mcp.py` (new) | `_extra_mcp_config` checks, session-start stop and pause |
| `tests/workflows/vscodeclaude/test_startup_script.py` | argv from a written spec, key unset / set |
| `tests/workflows/vscodeclaude/test_startup_script_posix.py` | platform file stays first, extra after it, strict after both |
| `docs/configuration/config.md` | template excerpt line + new `### [vscodeclaude]` section |
| `docs/coordinator-vscodeclaude.md` | config example + short "Extra MCP config" paragraph |
| `.claude/CLAUDE.md` | "Automated runs … have no wiki" line |

No new modules or folders.

## Steps

1. Config key: schema, template, `docs/configuration/config.md`.
2. Argv: `build_claude_argv` + `orchestrate` take `extra_mcp_config`; untrusted drops it.
3. Session-start check: `_starts_claude`, `_extra_mcp_config`, `run_session` wiring, test isolation fixture, remaining docs, `.claude/CLAUDE.md`.

## Out of scope

- Headless / automated steps and Jenkins workflows: no extra servers (decided in the issue).
- Per-repo override.
- Checking that Claude on Windows accepts `~/.claude.json` as an `--mcp-config` value: a manual `/mcp` check after merge.
