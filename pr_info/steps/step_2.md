# Step 2 — `config_readable.py` helpers + registry; getters in `user_config.py`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only. Write the tests first, then the code. One commit.

## WHERE
- New `src/mcp_coder/utils/config_readable.py`
- `src/mcp_coder/utils/user_config_schema.py` (mark readable fields)
- `src/mcp_coder/utils/user_config.py`
- New `tests/utils/test_config_readable.py`
- New `tests/utils/test_user_config_readable.py`
- `tests/utils/test_user_config_dispatch_delay.py` (import path only)

## WHAT

### `config_readable.py` (imports only stdlib; never imports `user_config`)
Module docstring: effective-value rules for the keys `mcp-coder config get` may print; shared by the runtime getters in `user_config.py`, so CLI and runtime validate and default identically. Helpers take the raw value returned by `get_config_values` (already type-checked).

```python
DEFAULT_CACHE_REFRESH_MINUTES = 1440
DEFAULT_DISPATCH_DELAY_SECONDS = 15
DEFAULT_EPIC_RUN_LANES = 2
DEFAULT_EPIC_RUN_MERGE = "ask"
EPIC_RUN_MERGE_MODES = ("ask", "on", "off")

def _positive_int(key: str, raw: object, default: int) -> tuple[int, str | None]: ...
def _cache_refresh_minutes(raw: object) -> tuple[int, str | None]: ...
def _dispatch_delay_seconds(raw: object) -> tuple[int, str | None]: ...
def _executor_capacity(raw: object) -> tuple[int | None, str | None]: ...
def _epic_run_lanes(raw: object) -> tuple[int, str | None]: ...
def _epic_run_merge(raw: object) -> tuple[str, str | None]: ...

READABLE: dict[str, Callable[[object], tuple[object, str | None]]] = {
    "coordinator.executor_capacity": _executor_capacity,
    "coordinator.cache_refresh_minutes": _cache_refresh_minutes,
    "coordinator.dispatch_delay_seconds": _dispatch_delay_seconds,
    "epic_run.lanes": _epic_run_lanes,
    "epic_run.merge": _epic_run_merge,
}
```

### ALGORITHM
```
_positive_int(key, raw, default):
    if raw is None: return default, None
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0: return raw, None
    return default, f"Invalid {key} value '{raw}' (must be a positive integer), using default {default}"
_executor_capacity(raw): same checks, but None for unset and for invalid
    (warning: "... (must be a positive integer), ignored")
_epic_run_merge(raw): None -> ("ask", None); str in MODES -> (raw, None);
    else ("ask", f"Invalid epic_run.merge value '{raw}' (must be one of ask, on, off), using default 'ask'")
```
The per-key helpers are one-line calls to `_positive_int` with their dotted key and `DEFAULT_*`.
A non-int string (e.g. `"invalid"`, only reachable via mocks today) falls to the invalid branch → default + warning; this keeps `tests/utils/test_user_config_cache_refresh.py` green.

### `user_config_schema.py`
Set `readable=True` on exactly the five registry fields.

### `user_config.py`
- Import from `.config_readable` the five private helpers (no `DEFAULT_*` needed).
- Delete the bodies of `get_cache_refresh_minutes` and `get_dispatch_delay_seconds` and the `DEFAULT_DISPATCH_DELAY_SECONDS` definition.
- Add (after `logger = ...`):
  ```python
  _T = TypeVar("_T")

  def _resolve(section: str, key: str, helper: Callable[[object], tuple[_T, str | None]]) -> _T:
      raw = get_config_values([(section, key, None)])[(section, key)]
      value, warning = helper(raw)
      if warning:
          logger.warning(warning)
      return value
  ```
- Getters (each: docstring with default + `Raises: ValueError` on wrong TOML type, body one line):
  ```python
  def get_cache_refresh_minutes() -> int        # _resolve("coordinator", "cache_refresh_minutes", _cache_refresh_minutes)
  def get_dispatch_delay_seconds() -> int       # _resolve("coordinator", "dispatch_delay_seconds", _dispatch_delay_seconds)
  def get_executor_capacity() -> int | None     # _resolve("coordinator", "executor_capacity", _executor_capacity)
  def get_epic_run_lanes() -> int               # _resolve("epic_run", "lanes", _epic_run_lanes)
  def get_epic_run_merge() -> str               # _resolve("epic_run", "merge", _epic_run_merge)
  ```
  Keep the existing `get_dispatch_delay_seconds` docstring content (quiet-period note).

## HOW
`_resolve` calls `get_config_values` through the module global, so existing patches of `mcp_coder.utils.user_config.get_config_values` / `load_config` keep working, and warnings still come from logger `mcp_coder.utils.user_config`.

## Tests (write first)
- `tests/utils/test_user_config_dispatch_delay.py`: import `DEFAULT_DISPATCH_DELAY_SECONDS` from `mcp_coder.utils.config_readable`; nothing else changes.
- `tests/utils/test_config_readable.py`:
  - `DEFAULT_*` values (1440, 15, 2, `"ask"`).
  - Parametrized `_positive_int`: `None` → default/no warning; `5` → 5; `0`, `-3`, `"x"` → default + warning naming the key.
  - `_executor_capacity`: `None` → `(None, None)`; `4` → 4; `0` → `None` + warning.
  - `_epic_run_merge`: `"ask"/"on"/"off"` pass; `"yes"`, `"ON"` → `"ask"` + warning.
  - Registry equals schema: `set(READABLE) == {f"{s}.{k}" for s, fs in _CONFIG_SCHEMA.items() for k, f in fs.items() if f.readable}`.
- `tests/utils/test_user_config_readable.py` (pattern of `test_user_config_dispatch_delay.py`: patch `mcp_coder.utils.user_config.load_config`):
  - `get_executor_capacity`: absent → `None`; `4` → 4; `0` → `None` + WARNING record; `"4"` and `true` → `ValueError` matching `executor_capacity`.
  - `get_epic_run_lanes`: absent → 2; `3` → 3; `0` → 2 + warning; `"3"` → `ValueError`.
  - `get_epic_run_merge`: absent → `"ask"`; `"on"` → `"on"`; `"yes"` → `"ask"` + warning; `true` → `ValueError` matching `merge`.

## DATA
Helpers return `(effective_value, warning_message_or_None)`. Getters return the effective value only.
