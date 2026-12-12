# Summary — #1794: config keys for executor capacity and `/epic_run` + read-only `mcp-coder config get`

## Goal

1. Three new `config.toml` keys with typed getters:
   - `[coordinator] executor_capacity` — int ≥ 1, optional, default `None` (unknown) → `get_executor_capacity()`
   - `[epic_run] lanes` — int ≥ 1, default `2` → `get_epic_run_lanes()`
   - `[epic_run] merge` — `"ask"` | `"on"` | `"off"`, default `"ask"` → `get_epic_run_merge()`
2. A read-only CLI command `mcp-coder config get [<section>[.<key>]] [--json]` so skills (which can't import Python or read `~/.mcp_coder/config.toml`) can read an **allowlist** of keys.

## Architectural / design changes

### Schema owns the allowlist
- `FieldDef` gets `readable: bool = False` (keyword default; existing positional uses unchanged).
- Readable fields: `coordinator.executor_capacity`, `coordinator.cache_refresh_minutes`, `coordinator.dispatch_delay_seconds`, `epic_run.lanes`, `epic_run.merge`. Nothing else.
- New schema section `epic_run`; new `[coordinator] executor_capacity` field. `verify` walks `_CONFIG_SCHEMA`, so this is all it needs.
- Secret guard: a test asserts no field whose name matches the upstream `SENSITIVE_KEY_PATTERNS` is readable (re-exported through the `mcp_coder.utils.log_utils` shim).

### New module `utils/config_readable.py` — value logic, no I/O
- Holds the `DEFAULT_*` constants (`DEFAULT_CACHE_REFRESH_MINUTES = 1440` is new; `DEFAULT_DISPATCH_DELAY_SECONDS` moves here), one private helper per readable key returning `(value, warning | None)`, and the `READABLE` registry (`dotted key → helper`).
- Helpers take the **raw value** already read and type-checked by `get_config_values`; they never read config. Two shared building blocks: `_positive_int(key, raw, default)` and the merge-mode check.
- It imports nothing from `user_config.py` → no import cycle.

### `utils/user_config.py` — reading stays where it is
- A private `_resolve(section, key, helper)` = `get_config_values` → helper → `logger.warning(warning)`. Every getter is one call to it, so runtime behaviour, patch targets (`mcp_coder.utils.user_config.get_config_values` / `load_config`) and the logger name stay the same.
- `get_cache_refresh_minutes` / `get_dispatch_delay_seconds` are refactored onto it (behaviour unchanged); three new getters are added.
- `get_readable_values(selector)` (~25 lines) returns the effective values for the CLI: same `get_config_values` read (env priority, type check, TOML errors), same helpers, plus `source` (`config` / `env` / `default`). The file gets net shorter per getter, so it grows only slightly overall.

### CLI `config get` (category TOOLS)
- Parser in `cli/parsers.py`, handler in new `cli/commands/config.py`, one routing line in `cli/main.py`.
- Output: values / JSON on stdout via `print`; warnings and errors on stderr.
- Exit codes: `0` ok (also for out-of-range / unknown enum → default + warning); `1` wrong TOML type or unparseable `config.toml` (every form — the shared `get_config_values` raises `ValueError`); `2` unknown / non-readable key or section with no readable keys → `"<arg>: not readable via config get"`. Bare `mcp-coder config` → "Please specify a config subcommand", exit 1.

### Decisions taken during planning (beyond the issue text)
| Topic | Decision |
|---|---|
| Wrong TOML type in section / all-keys / `--json` form | Exit 1, like the single-key form (one code path through `get_config_values`). |
| Section-form line format | Full dotted key: `epic_run.lanes = 2` (same as JSON keys and the all-keys form). |
| Single-key form | Argument equals a registry key exactly → bare value line. |
| `DEFAULT_*` location | `config_readable.py` (next to the helpers that use them); `test_user_config_dispatch_delay.py` imports from there (mypy strict forbids implicit re-export). |
| `cli-reference.md` ≤ 650 lines | Remove duplicated subsections (MCP Configuration, Claude Code Settings, First Time Setup); move setup flags/exit codes to `configuration/setup.md`; move `init`, `check branch-status`, `check file-size` details to a new `docs/cli-details.md`. Command headings stay (anchors and the doc test rely on them). |
| `user_config_template.py` | Unchanged (not in the acceptance criteria). |

## Files

### Created
- `src/mcp_coder/utils/config_readable.py`
- `src/mcp_coder/cli/commands/config.py`
- `tests/utils/test_config_readable.py`
- `tests/utils/test_user_config_readable.py`
- `tests/cli/commands/test_config_get.py`
- `docs/cli-details.md`

### Modified
- `src/mcp_coder/utils/user_config_schema.py` — `readable` flag, new fields/section
- `src/mcp_coder/utils/user_config.py` — `_resolve`, getters, `get_readable_values`
- `src/mcp_coder/utils/log_utils.py` — re-export `SENSITIVE_KEY_PATTERNS`
- `src/mcp_coder/cli/command_catalog.py` — `config get` entry (TOOLS)
- `src/mcp_coder/cli/parsers.py` — `add_config_parsers`
- `src/mcp_coder/cli/main.py` — register parser, route `config`
- `tests/utils/test_user_config_schema.py` — section set, flag, secret guard, verify
- `tests/utils/test_user_config_dispatch_delay.py` — constant import path
- `tests/cli/commands/test_help.py` — command count, TOOLS order
- `docs/cli-reference.md` — slimmed; `config get` row + section
- `docs/configuration/setup.md` — receives setup flags/exit codes
- `docs/configuration/config.md` — `executor_capacity`, `[epic_run]`, `config get`
- `docs/README.md` — link to `cli-details.md`

## Steps (one commit each)
1. Schema: `readable` flag, `executor_capacity`, `[epic_run]`, secret-guard re-export + tests.
2. `config_readable.py` helpers + registry; getters in `user_config.py`; mark readable fields.
3. `get_readable_values(selector)` in `user_config.py`.
4. Slim `docs/cli-reference.md` (docs only).
5. Document the new keys in `docs/configuration/config.md`.
6. CLI `mcp-coder config get` + catalog/help + `cli-reference.md` and `config.md` entries.
