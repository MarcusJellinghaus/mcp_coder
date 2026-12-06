# Step 17 — `open_path` and Open config

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_17.md`. Implement step 17
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/core/actions/menu.py` (`OPEN_CONFIG`)
- Modify `src/mcp_coder/hub/core/actions/__init__.py` (register)
- Modify `src/mcp_coder/hub/core/ui_registry.py` (`MENU_ENTRIES`)
- Create `src/mcp_coder/hub/ui/desktop.py`
- Modify `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS["open_config"]`)
- Modify `tests/hub/core/actions/test_menu.py`, `tests/hub/core/test_ui_registry.py`
- Create `tests/hub/ui/test_desktop.py`

## WHAT

```python
# hub/core/actions/menu.py
def _no_op(ctx: ActionContext, row: RowView | None) -> ActionResult    # ActionResult(ok=True)
OPEN_CONFIG = Action(id="open_config", label="Open config", order=40, scope="global",
                     applies=_always, run=_no_op)

# ui_registry.py
MenuEntry("Settings", "open_config", "Open config", 20, "open_config")

# hub/ui/desktop.py
def open_path(path: Path) -> bool
def open_config(result: ActionResult, key: IssueKey | None,
                repo: RepoName | None, engine: HubEngineLike,
                run_action: RunAction) -> None
```

## HOW

- `open_path`: `QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))` — works for a
  file and a folder (OS default app); the one shared helper (F6 reuses it).
- `open_config`: `open_path(get_config_file_path())` (`mcp_coder.utils.user_config`);
  on `False` → log a warning. The engine's `RegistryLoader` picks up edits by mtime.
- `UI_ACTIONS["open_config"] = open_config`.
- `desktop.py` imports `HubEngineLike` / `RunAction` from the Qt-free `hub/ui/base.py`,
  never from `extensions` (which imports `desktop`; one-way, no import cycle).

## ALGORITHM

```
open_config(result, key, repo, engine, run_action):
    path = get_config_file_path()
    if not open_path(path): logger.warning("Could not open %s", path)
```

## DATA

- `open_path` returns Qt's success flag.

## Tests (write first)

`tests/hub/core/actions/test_menu.py`: `OPEN_CONFIG` registered, global, run → `ok=True`;
`MENU_ENTRIES` lists Settings → Repos…, Open config.

`tests/hub/ui/test_desktop.py` (`hub_ui_integration`, `QDesktopServices.openUrl`
monkeypatched to record URLs and return True):
- `open_path(tmp_path / "f.toml")` and `open_path(tmp_path)` → recorded
  `QUrl.fromLocalFile` URLs.
- Settings → Open config in a window (runner scripted `open_config` → ok) opens
  `get_config_file_path()` (patched to `tmp_path / "config.toml"`).
