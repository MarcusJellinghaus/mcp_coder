# Summary — #1689: split `src/mcp_coder/utils/user_config.py` (714 lines)

Part of epic #1629 (split all files over 650 lines). **Pure move**: no behaviour change.
Rules: `.claude/knowledge_base/refactoring_principles.md`, `docs/processes-prompts/refactoring-guide.md`.

## Goal

Every touched file well below 650 lines:

| File | Before | After (approx.) |
|---|---|---|
| `src/mcp_coder/utils/user_config.py` | 714 | ~525 |
| `src/mcp_coder/utils/user_config_schema.py` | new | ~95 |
| `src/mcp_coder/utils/user_config_template.py` | new | ~110 |
| `tests/utils/test_user_config.py` | 603 | ~430 |
| `tests/utils/test_user_config_template.py` (renamed) | ~260 | ~255 |
| `tests/utils/test_user_config_schema.py` | ~295 | ~295 |
| `tests/config/test_toml_utils.py` | ~130 | ~305 |

## Architectural / design changes

`user_config.py` mixed three concerns. They are split into three sibling modules inside `mcp_coder.utils`:

```
user_config_schema.py    FieldDef, _CONFIG_SCHEMA, _get_field_def      (data; no internal imports)
        ^
        |  imports
user_config.py           get_config_file_path, load_config, get_config_values,
        ^                verify_config (+ helpers), find_repo_section_by_url,
        |  imports       get_cache_refresh_minutes, get_dispatch_delay_seconds
user_config_template.py  create_default_config                          (writes the default config.toml)
```

- Import direction: `user_config` → `user_config_schema`; `user_config_template` → `user_config` (for `get_config_file_path`) and `.log_utils` (for `log_function_call`). No cycle.
- Same package (`mcp_coder.utils`): one import-linter layer, one tach module → no `.importlinter` / `tach.toml` change.
- Package API unchanged: `mcp_coder.utils.create_default_config` is still re-exported by `utils/__init__.py`, now from `.user_config_template`. `__all__` unchanged.
- Private names stay private (`_CONFIG_SCHEMA`, `_get_field_def`); W0212 is disabled project-wide.
- The verification functions stay in `user_config.py` on purpose: `verify_config` calls `get_config_file_path()` directly and via `load_config()`; one patch string per test must redirect both.
- `create_default_config` logs under `mcp_coder.utils.user_config_template` afterwards; nothing filters on the old logger name.
- Tests mirror source: `TestCreateDefaultConfig` lives in `test_user_config_template.py`; `TestFormatTomlError` (tests `mcp_coder.config.toml_utils.format_toml_error`) moves to `tests/config/test_toml_utils.py`.

## How the moves are done (decision)

Moves are done **by hand: whole top-level statements, cut and pasted unchanged** ("How to move", step 2, in `refactoring_principles.md`; epic #1629 "Cross-cutting" fallback). Reason, from the `move_symbol` dry runs:

- It touches no test file and not `utils/__init__.py` (the function-local import in `tests/cli/commands/test_init.py` is not rewritten).
- It leaves `create_default_config` in the old `from ...user_config import (...)` lines of the CLI consumers (→ ImportError) while rewriting call sites to `user_config_template.create_default_config()` (which would also break ~40 patches of `<cli module>.create_default_config`).
- The `FieldDef` and `_CONFIG_SCHEMA` diffs overlap (every `FieldDef(...)` in the schema gets module-qualified).

Undoing that output costs more edits than the hand move. The compact diff verifies the moved blocks are byte-identical (it suppresses identical moved code).

## Allowed edits besides moved code

- Import statements.
- Module docstrings for the two new modules.
- 11 patch targets `"mcp_coder.utils.user_config.get_config_file_path"` → `"mcp_coder.utils.user_config_template.get_config_file_path"` (10 in the renamed test file, 1 in `tests/cli/commands/test_init.py`).
- Rename `tests/utils/test_user_config_create_default.py` → `tests/utils/test_user_config_template.py` (`move_file`, keeps history).
- Stale test module docstrings:
  - `tests/utils/test_user_config_schema.py`: "… in user_config module." → "… in user_config_schema and user_config modules."
  - `tests/utils/test_user_config_template.py`: keep the whole docstring, including the "Split out of ``test_user_config.py``, following …" sentence; replace only stale file/module names in it with the new ones (issue #1689: "replace the stale names only"). The sentence is not deleted.

## Files created / modified

**Created**
- `src/mcp_coder/utils/user_config_schema.py`
- `src/mcp_coder/utils/user_config_template.py`

**Renamed**
- `tests/utils/test_user_config_create_default.py` → `tests/utils/test_user_config_template.py`

**Modified**
- `src/mcp_coder/utils/user_config.py` (code moved out, imports)
- `src/mcp_coder/utils/__init__.py` (re-export import line)
- `src/mcp_coder/cli/commands/init.py` (import)
- `src/mcp_coder/cli/commands/coordinator/commands.py` (import)
- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py` (import)
- `tests/utils/test_user_config.py` (class moved out, imports)
- `tests/utils/test_user_config_schema.py` (imports, docstring)
- `tests/utils/test_user_config_dispatch_delay.py` (import)
- `tests/cli/test_resolver_utils.py` (import)
- `tests/cli/commands/test_init.py` (function-local import, 1 patch target)
- `tests/config/test_toml_utils.py` (class moved in, imports)

**Not changed:** `.importlinter`, `tach.toml`, `pyproject.toml` (the `DOC502` ignore for `user_config.py` stays; `get_dispatch_delay_seconds` stays), `vulture_whitelist.py`, docs (the `docs/hub/data-inventory/` citations are dated snapshots; leave them).

## Test-count baseline (before step 1)

`--collect-only` over these files collects **161** tests:

| File | Before | After |
|---|---|---|
| `tests/utils/test_user_config.py` | 27 | 19 |
| `tests/utils/test_user_config_create_default.py` → `test_user_config_template.py` | 10 | 10 |
| `tests/utils/test_user_config_schema.py` | 25 | 25 |
| `tests/config/test_toml_utils.py` | 18 | 26 |
| `tests/cli/commands/test_init.py` | 31 | 31 |
| `tests/cli/test_resolver_utils.py` | 40 | 40 |
| `tests/utils/test_user_config_dispatch_delay.py` | 10 | 10 |

Moved classes: `TestCreateDefaultConfig` (10 tests), `TestFormatTomlError` (8 tests). Neither carries markers.

## Steps

1. `step_1.md` — move the schema (`FieldDef`, `_CONFIG_SCHEMA`, `_get_field_def`) to `user_config_schema.py`.
2. `step_2.md` — rename the test file, move `create_default_config` to `user_config_template.py`, update consumers, retarget 11 patches (one commit: a missed patch would still resolve but write the real `~/.mcp_coder/config.toml`).
3. `step_3.md` — move `TestFormatTomlError` to `tests/config/test_toml_utils.py`, plus the final verification.

## Pytest unit filter (used in every step)

```python
markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]
```
