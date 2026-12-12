# Step 1 — Schema: `readable` flag, `executor_capacity`, `[epic_run]`, secret guard

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only. Write the tests first, then the code. One commit.

## WHERE
- `src/mcp_coder/utils/user_config_schema.py`
- `src/mcp_coder/utils/log_utils.py`
- `tests/utils/test_user_config_schema.py`

## WHAT
1. `FieldDef` gains a keyword field after `env_var`:
   ```python
   readable: bool = False  # readable via `mcp-coder config get`
   ```
   Update the module docstring: fields also say whether `config get` may print them.
2. `_CONFIG_SCHEMA`:
   - `"coordinator"`: add `"executor_capacity": FieldDef(int)`.
   - New section `"epic_run"`: `{"lanes": FieldDef(int), "merge": FieldDef(str)}` (place after `"coordinator.repos.*"` or after `"coordinator"`; order only affects `verify` output).
   - Do **not** set `readable=True` yet (step 2 adds the registry and the flags together).
3. `log_utils.py` shim: import `SENSITIVE_KEY_PATTERNS` from `mcp_coder_utils.redaction` (same import line as `REDACTED_VALUE`) and add it to `__all__`.

## HOW
No new imports elsewhere. `verify` walks `_CONFIG_SCHEMA`, so it now knows `[epic_run]` and `executor_capacity`.

## Tests (write first) — `tests/utils/test_user_config_schema.py`
- `test_schema_has_all_known_sections`: add `"epic_run"` to the expected set.
- `test_field_def_defaults`: also assert `f.readable is False`.
- New `test_schema_new_keys`: `_get_field_def("coordinator", "executor_capacity").field_type is int`; `epic_run.lanes` is `int`; `epic_run.merge` is `str`.
- New `test_no_sensitive_field_is_readable`:
  ```python
  from mcp_coder.utils.log_utils import SENSITIVE_KEY_PATTERNS
  offenders = [f"{s}.{k}" for s, fields in _CONFIG_SCHEMA.items()
               for k, f in fields.items()
               if f.readable and any(p in k.lower() for p in SENSITIVE_KEY_PATTERNS)]
  assert not offenders
  ```
  Plus a sanity assert that the patterns cover `api_key` and `token` (`any(p in "api_key" ...)`).
- New `test_verify_knows_new_keys`: patch `mcp_coder.utils.user_config.get_config_file_path` to a tmp `config.toml` containing `[coordinator]\nexecutor_capacity = 4\n[epic_run]\nlanes = 3\nmerge = "on"\n`; call `verify_config()`; assert no entry has `status == "warning"` and `"unknown key"` in its value.

## DATA
`FieldDef(field_type, required=False, env_var=None, readable=False)` — frozen, slotted dataclass.
