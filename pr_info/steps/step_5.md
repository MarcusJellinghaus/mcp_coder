# Step 5 — Registrations: `launch.bot` toolbar toggle and Launch bot repo setting

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only.
> Write / update the tests first, then the code. Run pylint, mypy, lint-imports,
> the fast pytest set and the `hub_ui_integration` marker run; format; one commit.

## Precondition

The `hub_ui_integration` run needs PySide6 and pytest-qt. If the marker run skips
`tests/hub/ui/test_repo_dialog.py` or `tests/hub/ui/test_window_chrome.py` because
Qt is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/core/settings_ui.py`
- `tests/hub/core/test_ui_registry.py`
- `tests/hub/core/test_settings_ui.py`
- `tests/hub/ui/test_repo_dialog.py`
- `tests/hub/ui/test_window_chrome.py`

## WHAT

`ui_registry.py`:

```python
LAUNCH_BOT_TOOLTIP = (
    "Dispatch bot workflows to Jenkins for the enabled repos, as "
    "`mcp-coder coordinator --all` does. A scheduled coordinator job still "
    "dispatches every configured repo: turning a repo off here doesn't stop it."
)

TOOLBAR_TOGGLES = [
    ...,  # the three filters, unchanged
    ToolbarToggle("launch_bot", "Launch bot", 40, "launch.bot", tooltip=LAUNCH_BOT_TOOLTIP),
]
```

`settings_ui.py`:

```python
def _bot_value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
    """Return ``repos.<repo>.bot`` (default ``False``)."""

LAUNCH_BOT = RepoSetting(
    id="bot",
    label="Launch bot",
    order=30,                     # 20 is left for F1's Launch interactive
    kind="toggle",
    key="repos.{repo}.bot",
    value=_bot_value,
    tooltip=LAUNCH_BOT_TOOLTIP,
    disabled=bot_config_error,    # from cycles.launch_bot (step 2)
)

REPO_SETTINGS: list[RepoSetting] = [SHOW, LAUNCH_BOT]
```

## HOW

- `settings_ui` imports `LAUNCH_BOT_TOOLTIP` from `.ui_registry` and
  `bot_config_error` from `.cycles.launch_bot` (no import cycle: neither imports
  `settings_ui`).
- The toolbar needs no window change: `HubMainWindow` already reads the checked
  state from `hub.json`, writes through `apply_toggle` (non-filter key →
  `settings.update`) and disables `launch.*` keys under `--no-launch`.
- `RepoDialog` (step 1) shows the `bot_config_error` reason as the tooltip of a
  disabled entry.
- Tests that open the real dialog patch `launch_bot.load_repo_config` /
  `validate_repo_config`, so no test reads the user's `config.toml`.

## DATA

`launch.bot` and `repos.<name>.bot` default to `False` (`settings.DEFAULTS`, unchanged).

## Tests (first)

- `test_ui_registry.py`: pinning list gains
  `("launch_bot", "Launch bot", 40, "launch.bot")` and its tooltip;
  `test_fake_toggle_and_menu_entry_are_listed` expects `len == 5`;
  `apply_toggle(engine, <launch_bot toggle>, True)` writes `launch.bot`.
- `test_settings_ui.py`: `REPO_SETTINGS == [SHOW, LAUNCH_BOT]`; id / kind / key /
  tooltip; value default `False` and reads `repos.<name>.bot`;
  `LAUNCH_BOT.disabled is bot_config_error`.
- `test_repo_dialog.py`: autouse fixture patching `launch_bot.load_repo_config` /
  `validate_repo_config` (no config error);
  `test_settings_menu_opens_the_repo_dialog` expects `(A, "show"), (A, "bot"), (B, "show"), (B, "bot")`.
- `test_window_chrome.py::test_no_launch_disables_only_launch_toggles`: the
  "others" exclude every toggle whose key starts with `launch.` (now `interactive`
  and `launch_bot`), and `launch_bot` follows `launch_enabled`.
