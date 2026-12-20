# Step 5 – `verify` shows boolean values

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`: `_verify_section`
shows a valid boolean as `<key> true (config.toml)` / `<key> false (config.toml)`. Write the
tests first, then the change, then the docs. Run the project's checks and make one commit.

## WHERE

- `src/mcp_coder/utils/user_config.py` – `_verify_section`, the valid-value branch (~line 259)
- `tests/utils/test_verify_config.py` – new tests
- `docs/cli-details.md` – `verify` paragraph (line 42)

## WHAT

`_verify_section(section_name, section_data, fields, entries) -> bool`: the signature and
return value are unchanged. Only the `"value"` text of the `ok` entry changes for booleans.

## ALGORITHM (valid config value branch)

```
if isinstance(config_value, bool):
    shown = "true" if config_value else "false"
else:
    shown = "configured"            # other types can be tokens: never show them
entries.append({"label": f"[{section_name}]", "status": "ok",
                "value": f"{key} {shown} (config.toml)"})
```

- The key stays the first word: `print_config_section` splits the value at the first space
  into the key column and the rest.
- The env-var branch and "not configured" (missing boolean) stay unchanged.
- An invalid type stays an error (the branch before this one).

## Tests (first) – in `test_verify_config.py`

Follow the existing pattern: write a `config.toml` to `tmp_path`, monkeypatch the path,
call `verify_config()`.

1. A repo section with `auto_merge = false` and `issue_conversation = true` → the entries
   contain `"auto_merge false (config.toml)"` and `"issue_conversation true (config.toml)"`.
2. The same config → the `repo_url` entry still reads `"repo_url configured (config.toml)"`.
3. A repo section without `auto_merge` → its entry still contains `"auto_merge not configured"`.

## Docs

`docs/cli-details.md:42`, in the `CONFIG (…)` part, add: "boolean settings show their
value, `true` or `false`".

## DATA

The entry dicts keep their keys `label`, `status` and `value`; only the `value` text
changes for booleans.
