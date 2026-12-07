# Step 1 — Registrations: Launch interactive toggles and read-only `auto_merge`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/core/settings_ui.py`
- Tests: `tests/hub/core/test_ui_registry.py`, `tests/hub/core/test_settings_ui.py`

## WHAT

`ui_registry.py`: append to `TOOLBAR_TOGGLES`

```python
ToolbarToggle(
    "launch_interactive",
    "Launch interactive",
    40,
    "launch.interactive",
    tooltip="Start, restart and clean up interactive sessions of the enabled repos",
)
```

`settings_ui.py`:

```python
def _interactive_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    """Return ``repos.<repo>.interactive`` (default ``False``)."""

def _auto_merge_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> str:
    """Return ``"on"`` / ``"off"`` from config.toml ``[coordinator.repos.<repo>] auto_merge``."""

INTERACTIVE = RepoSetting(
    id="interactive", label="Launch interactive", order=20, kind="toggle",
    key="repos.{repo}.interactive", value=_interactive_value,
    tooltip="Start, restart and clean up this repo's interactive sessions",
)
AUTO_MERGE = RepoSetting(
    id="auto_merge", label="auto_merge", order=30, kind="readonly",
    key=None, value=_auto_merge_value,
    tooltip="From config.toml (read-only)",
)
REPO_SETTINGS: list[RepoSetting] = [SHOW, INTERACTIVE, AUTO_MERGE]
```

## HOW

- `settings_ui.py` imports `get_config_values` from `mcp_coder.utils.user_config`
  as a module-level name, so tests can patch `settings_ui.get_config_values`.
- No UI change: H1b's dialog renders `toggle` / `readonly` kinds, and
  `locked_by_no_launch` already disables `launch.*` and `repos.<name>.interactive`
  under `--no-launch`.
- `DEFAULTS` in `settings.py` already holds `launch.interactive` and
  `repos.*.interactive` (both `False`); do not change it.
- `tests/hub/ui/test_window_chrome.py` registers its own `LAUNCH` probe with a
  different id; leave it as is.

## ALGORITHM (`_auto_merge_value`)

```
section = f"coordinator.repos.{repo}"
value = get_config_values([(section, "auto_merge", None)])[(section, "auto_merge")]
return "on" if value is True else "off"
```

## DATA

- `_auto_merge_value` → `str` (`"on"` / `"off"`), the same truth rule as `RepoRef.auto_merge`.
- `_interactive_value` → `bool`.

## Tests (write first)

- `test_ui_registry.py`: update `test_show_toggles_registered` to include
  `("launch_interactive", "Launch interactive", 40, "launch.interactive")`, and
  change the length assertion in `test_fake_toggle_and_menu_entry_are_listed`
  from 4 to 5.
- `test_settings_ui.py`:
  - `REPO_SETTINGS == [SHOW, INTERACTIVE, AUTO_MERGE]`.
  - `setting_key(INTERACTIVE, "a") == "repos.a.interactive"`.
  - `_interactive_value` reads saved / default values.
  - `AUTO_MERGE.value` with `get_config_values` monkeypatched returns `"on"` for
    `True` and `"off"` for `None`, and the patched function is called with
    section `coordinator.repos.<repo>`.
  - `AUTO_MERGE.key is None`.
