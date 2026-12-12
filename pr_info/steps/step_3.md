# Step 3 — `get_readable_values(selector)` in `user_config.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only. Write the tests first, then the code. One commit.

## WHERE
- `src/mcp_coder/utils/user_config.py`
- `tests/utils/test_user_config_readable.py` (extend)

## WHAT
```python
def get_readable_values(selector: str | None) -> dict[str, dict[str, Any]]:
    """Effective values of the readable keys matching selector (None = all).

    Matching is by dotted segments: "epic_run" matches "epic_run.lanes",
    "epic" matches nothing.

    Returns:
        {dotted_key: {"value": ..., "source": "config"|"env"|"default"[, "warning": str]}}
        in registry order; empty dict when no readable key matches.

    A matched key with the wrong TOML type falls back to its default with
    source "default" and a "warning" holding the error text, unless the
    selector names exactly one key.

    Raises:
        ValueError: If config.toml is unparseable, or the selector names exactly
            one key and that key has the wrong TOML type.
    """
```

## HOW
Uses `READABLE` (import from `.config_readable`), `load_config`, `get_config_values`, `_get_field_def` (already imported) and `os.getenv`. No logging here — the caller prints warnings.

## ALGORITHM
```
keys = [k for k in READABLE if selector is None or k == selector or k.startswith(selector + ".")]
if not keys: return {}
load_config()                      # once: unparseable config.toml raises ValueError in every form
single = selector in READABLE      # selector names exactly one key
for k in keys: section, name = k.rsplit(".", 1)
    try: raw_value = get_config_values([(section, name, None)])[(section, name)]   # one key at a time
    except ValueError as e:
        if single: raise                              # wrong TOML type, single-key form → exit 1
        value, _ = READABLE[k](None)                   # default
        result[k] = {"value": value, "source": "default", "warning": str(e)}; continue
    value, warning = READABLE[k](raw_value)
    field = _get_field_def(section, name)
    source = "default" if raw_value is None or warning else "env" if field and field.env_var and os.getenv(field.env_var) else "config"
    result[k] = {"value": value, "source": source} (+ "warning": warning when set)
```
The per-key `get_config_values` calls re-read the file (at most five small reads); the upfront `load_config()` keeps a parse error from being turned into a per-key warning.

## Tests (write first) — `tests/utils/test_user_config_readable.py`
Patch `mcp_coder.utils.user_config.load_config`.
- `None` selector with `{}` config → all five keys, every `source == "default"`, `executor_capacity` value `None`, order equals `list(READABLE)`.
- `"epic_run"` with `{"epic_run": {"merge": "on"}}` → exactly `epic_run.lanes` (default, 2) and `epic_run.merge` (`"on"`, `config`).
- `"epic_run.lanes"` → one key.
- `"epic"`, `"github"`, `"github.token"`, `"llm.langchain.api_key"`, `"epic_run.lanes.x"` → `{}`.
- Out-of-range: `{"epic_run": {"lanes": 0}}` → value 2, `source == "default"`, `"warning"` contains `'0'`.
- Wrong type: `{"epic_run": {"lanes": "3"}}` with selector `"epic_run.lanes"` → `ValueError`; with selector `"epic_run"` (and `None`) → no exception, `epic_run.lanes` has value 2, `source == "default"`, `"warning"` contains `lanes` and `'3'`; `epic_run.merge` is unaffected.
- Unparseable: `load_config` raising `ValueError` → `ValueError` for selectors `"epic_run.lanes"`, `"epic_run"` and `None`.
- Env source (no readable field has an `env_var` today, so simulate one): patch `mcp_coder.utils.user_config._get_field_def` to return `FieldDef(str, env_var="X_MERGE", readable=True)` and set env `X_MERGE=on`; selector `"epic_run.merge"` → value `"on"`, `source == "env"`. (Use a `str` field: env values are strings, so an `int` field would fall back to the default with a warning.)

## DATA
`dict[str, dict[str, Any]]`, JSON-serialisable as-is (values are `int`, `str` or `None`).
