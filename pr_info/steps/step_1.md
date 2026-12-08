# Step 1 — `local_path` config and `RepoRef.local_path`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Run pylint, mypy and the fast pytest set (see summary), run the formatter, and make exactly one commit.

## WHERE

- `src/mcp_coder/utils/user_config.py` — `_CONFIG_SCHEMA["coordinator.repos.*"]`, default config template (the commented `# [coordinator.repos.your_repo_name]` example near line 348)
- `src/mcp_coder/hub/core/repos.py` — `_REPO_KEYS`, `RepoRef`, `_load_ref`
- `docs/configuration/config.md` — repo key table (row next to `setup_commands_windows`, ~line 655)
- Tests: `tests/utils/test_user_config_schema.py`, `tests/hub/core/test_repos.py`

## WHAT

- Schema: `"local_path": FieldDef(str)` in `coordinator.repos.*`.
- Template: one commented line under the `your_repo_name` example, e.g. `# local_path = "C:/path/to/your/clone"  # hub: open-only folder for "Open session"`.
- `RepoRef.local_path: Path | None = None` — **last** field, with default, so existing `RepoRef(...)` calls in tests stay valid.
- `_REPO_KEYS` gains `"local_path"`.

## ALGORITHM (`_load_ref`)

```
raw = values[(section, "local_path")]
local_path = Path(raw) if isinstance(raw, str) and raw else None
return RepoRef(..., local_path=local_path)
# a wrongly typed value: get_config_values raises ValueError -> load_registry puts the repo in errors
```

## DATA

`RepoRef(..., local_path=Path("C:/clones/coder"))` or `local_path=None`.

## Tests (write first)

- `test_user_config_schema.py`: `test_schema_repo_local_path` — `_get_field_def("coordinator.repos.myrepo", "local_path")` is a `FieldDef` with `field_type is str`.
- `test_repos.py` (use the file's existing config-writing pattern):
  - `local_path = "C:/clones/coder"` → `ref.local_path == Path("C:/clones/coder")`.
  - key absent → `ref.local_path is None`; empty string → `None`.
  - `local_path = 5` → the repo is in `registry.errors`, no `RepoRef`.

## Docs

`docs/configuration/config.md`: row `local_path` | str | hub only: your own clone of the repo. "Open session" in the hub's repo dialog only opens VS Code on it (nothing written, no git command); Verify is disabled for it. | No | — |
