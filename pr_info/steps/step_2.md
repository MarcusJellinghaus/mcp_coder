# Step 2 — Status bar names the line, a click opens a window

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Step 1 is done. Implement step 2
> only, tests first. Then run the project's checks and fix what they report.

## WHERE

`src/mcp_coder/hub/`: `core/{repos,model,engine,engine_publish,publish,launch_notices}.py`,
`core/cycles/base.py`, `core/footer/{basic,base}.py`, `core/actions/{menu,__init__}.py`,
`ui/desktop.py`, `ui/extensions/__init__.py`.
Docs: `docs/hub/data-model.md`, `docs/hub/data-inventory/snapshot-footer.md`.

## WHAT

```python
# core/repos.py  (re-export from model.py like RepoName)
@dataclass(frozen=True)
class ConfigProblem:
    file: Path
    line: int | None
    message: str

# core/model.py
CONFIG_ERROR_ACTION = "config_error_dialog"

# core/actions/menu.py
def _config_error(ctx: ActionContext, row: RowView | None) -> ActionResult: ...
CONFIG_ERROR: Action  # id=CONFIG_ERROR_ACTION, scope="global", applies=_always, order=55

# ui/desktop.py
def show_config_error(
    result: ActionResult, key: IssueKey | None, repo: RepoName | None,
    engine: HubEngineLike, run_action: RunAction,
) -> None: ...
```

## HOW

- `str | None` becomes `ConfigProblem | None` for: `RegistryLoader._error` and `.current()`,
  `RegistryProvider`, `empty_registry`, the engine's `_registry`, `PublishInputs`,
  `HubSnapshot.config_error`, `apply_settings_notices`, `launch_repo_sets`.
- `RegistryLoader.current` catches `UserConfigError` and builds
  `ConfigProblem(exc.path, exc.line, str(exc))`.
- `publish._with_footer`: `action=item.action or segment.action`. Update the docstrings of
  `FooterItem` and `FooterSegment` to match.
- `CONFIG_ERROR` goes into `ACTIONS` directly after `RUN_VERIFY` (tests pin the list's end).
- `UI_ACTIONS[CONFIG_ERROR_ACTION] = show_config_error`.
- `hub/core` imports no Qt. The priority in `render_engine_state` stays: config error, pause,
  source errors. The last two get no action.

## ALGORITHM

Footer:

```
text = f"config error: {problem.file.name}" + (f" line {line}" if line is not None else "")
FooterItem(text, f"{problem.message}\n\nClick for details", DARK_RED, action=CONFIG_ERROR_ACTION)
```

Action: `return ActionResult(ok=True, payload=ctx.snapshot.config_error)`

Window:

```
if not isinstance(result.payload, ConfigProblem): return     # error gone, or action failed
dialog = show_text_dialog("Config error", problem.message, QApplication.activeWindow(), copy=True)
add "Open config.toml" (ActionRole) to dialog.findChild(QDialogButtonBox)
on click: open_path(problem.file); log "Could not open <path>" when it returns False
```

Share the open-and-warn lines with `open_config`.

## DATA

`ActionResult.payload`: the `ConfigProblem`, or `None` when the error is gone.

## Docs

- `data-model.md`: `config_error` type and fields; `FooterItem.action` may come from the renderer.
- `snapshot-footer.md`: `engine_state` row (text, click, window) and the "Footer zones" bullet.

## TESTS

Write first.

- `tests/hub/builders.py`: add a small `ConfigProblem` helper. Replace string `config_error` /
  registry errors in the test files listed in the summary.
- `core/test_repos.py`: loader returns file and line; `line is None` at end of document; the error
  clears once the file is fixed. Leak test: for a made-up secret as a value, a key and a table
  name in a broken file, it is absent from the footer item's text and tooltip, from the problem's
  message and from `build_diagnostics(...)`.
  Wrong-type case: the made-up secret is a value of the wrong type in a repo section (e.g.
  `auto_merge`). Load it, check it lands in `registry.errors`, and publish a snapshot with that repo
  shown (`repos.<name>.show`), so `RepoState.error` holds the message. The secret is absent from
  every footer item's text and tooltip (including `last_fetch`, which must name the repo's error) and
  from `build_diagnostics(...)`.
- `core/footer/test_basic.py`: text with and without line, tooltip hint, action set; pause and
  source errors have no action.
- `core/test_publish.py`: an item's own action survives publishing; otherwise the segment's.
- `core/actions/test_menu.py`: payload is the snapshot's problem, or `None`.
- `ui/test_desktop.py`: a click on the footer label opens the window with the full message; Copy
  fills the clipboard; Open config.toml opens the file; a second click opens a second window;
  payload `None` opens nothing.

Slow or integration tests: `tests/hub/ui/test_desktop.py` (`hub_ui_integration`).
