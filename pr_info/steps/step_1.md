# Step 1 — Registrations: Launch interactive toggles and read-only `auto_merge`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/core/settings_ui.py`
- Tests: `tests/hub/core/test_ui_registry.py`, `tests/hub/core/test_settings_ui.py`,
  `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_repo_dialog.py`
  (`hub_ui_integration`; see Tests below)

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
  different id. With the real `launch_interactive` toggle registered,
  `test_no_launch_disables_only_launch_toggles` (lines 161-163) fails: it
  expects every toggle except `"interactive"` to stay enabled. Update it: for
  each entry of `window.toggle_actions`, look up its `ToolbarToggle` key and
  assert `isEnabled() is not (no_launch and locked_by_no_launch(key))`. Every
  locked toggle (`launch.interactive` of both the probe and the real toggle)
  is disabled under `--no-launch`; no `"interactive"` id is hard-coded.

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
- `tests/hub/ui/test_window_chrome.py`: `test_no_launch_disables_only_launch_toggles`
  as described under HOW.
- `tests/hub/ui/test_repo_dialog.py`:
  - `test_settings_menu_opens_the_repo_dialog` (line 105): expect
    `{(r, s) for r in (A, B) for s in ("show", "interactive", "auto_merge")}`.
  - In that test and in `test_show_checkbox_reflects_and_writes_the_setting`,
    monkeypatch `settings_ui.get_config_values` to a fake returning
    `{(section, "auto_merge"): None}`, so `_auto_merge_value` never reads the
    developer's real config.toml.
- These UI tests run in the hub UI suite run listed in the summary's checks.
