# Step 13 — Repos… action and repo settings dialog

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_13.md`. Implement step 13
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Create `src/mcp_coder/hub/core/actions/menu.py`
- Modify `src/mcp_coder/hub/core/actions/__init__.py` (register `REPOS`)
- Modify `src/mcp_coder/hub/core/ui_registry.py` (`MENU_ENTRIES` + Repos…)
- Create `src/mcp_coder/hub/ui/repo_dialog.py`
- Modify `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS["repos"]`)
- Create `tests/hub/core/actions/test_menu.py`, `tests/hub/ui/test_repo_dialog.py`
- Update `tests/hub/core/test_ui_registry.py` (the menu entry list assertion)

## WHAT

```python
# hub/core/actions/menu.py
@dataclass(frozen=True)
class ReposPayload:
    repos: tuple[RepoName, ...]          # every configured repo, shown or not
    no_launch: bool
    snapshot: HubSnapshot

def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool
def _repos(ctx: ActionContext, row: RowView | None) -> ActionResult
REPOS = Action(id="repos", label="Repos…", order=30, scope="global", applies=_always, run=_repos)

# ui_registry.py
MenuEntry("Settings", "repos", "Repos…", 10, "repos")

# hub/ui/repo_dialog.py
WidgetFactory = Callable[[RepoSetting, RepoName, Any, HubEngineLike, bool], QWidget]
WIDGET_KINDS: dict[str, WidgetFactory] = {"toggle": _toggle, "readonly": _readonly}

class RepoDialog(QDialog):
    def __init__(self, payload: ReposPayload, engine: HubEngineLike,
                 parent: QWidget | None = None) -> None

def open_repo_dialog(result: ActionResult, key: IssueKey | None,
                     repo: RepoName | None, engine: HubEngineLike) -> None
```

## HOW

- `_repos` has no side effects: it returns `ActionResult(ok=True, payload=ReposPayload(
  tuple(ref.name for ref in ctx.registry.refs), ctx.options.no_launch, ctx.snapshot))`.
  The dialog needs the registry (hidden repos too) and `no_launch`, which only the core
  action context has.
- `RepoDialog`: title "Repos"; one `QGroupBox(repo)` per repo with a `QFormLayout`; for
  each `settings_ui.REPO_SETTINGS` entry (module attribute, sorted by `order`):
  `value = setting.value(repo, engine.settings.snapshot(), payload.snapshot)`,
  `key = setting_key(setting, repo)`,
  `disabled = payload.no_launch and key is not None and locked_by_no_launch(key)`,
  `factory = WIDGET_KINDS.get(setting.kind)`; unknown kind → skip (F12 adds `link`,
  `button`, `text`); add row `(setting.label, widget)` with `setting.tooltip`.
- `_toggle`: `QCheckBox` checked = `bool(value)`, disabled per flag; `toggled` →
  `engine.settings.update(key, lambda _o: checked)` (default `notify=True`: triggers
  the `issue_cache` refresh / cycle stop). `_readonly`: `QLabel(str(value))`.
- `open_repo_dialog`: `payload = result.payload` (assert `isinstance(..., ReposPayload)`),
  `RepoDialog(payload, engine, QApplication.activeWindow())`,
  `setAttribute(WA_DeleteOnClose)`, `show()` (non-modal).
- `extensions/__init__.py`: `UI_ACTIONS: dict[str, UiActionHandler] = {"repos": open_repo_dialog}`.

## ALGORITHM

```
for repo in payload.repos:
    box = QGroupBox(repo); form = QFormLayout(box)
    for s in sorted(REPO_SETTINGS, key=order):
        factory = WIDGET_KINDS.get(s.kind); if factory is None: continue
        form.addRow(s.label, factory(s, repo, s.value(repo, settings, payload.snapshot), engine, disabled))
```

## DATA

- `ReposPayload` as above; widgets write `repos.<name>.<field>` in `hub.json`.

## Tests (write first)

`tests/hub/core/actions/test_menu.py` (Qt-free):
- `REPOS` is in `ACTIONS`, global, always applies; run with an `ActionContext` over
  `make_registry("a", "b")` and `HubOptions(no_launch=True)` → payload repos `("a", "b")`,
  `no_launch` True.

`tests/hub/ui/test_repo_dialog.py` (`hub_ui_integration`):
- The Settings menu has "Repos…"; triggering it (runner scripted with a `ReposPayload`
  for two repos) opens a `RepoDialog` (`qtbot.waitUntil` on `QApplication.topLevelWidgets()`).
- The Show checkbox reflects `repos.<name>.show`; unticking writes `False` through
  `engine.settings` with `notify=True` (on-change callback called).
- A fake `REPO_SETTINGS` entry of kind `readonly` shows its value; a fake kind `link`
  is skipped without error; a fake `WIDGET_KINDS["link"]` factory registered in the test
  is used (no change to `repo_dialog.py`).
- `no_launch=True` payload: fake `interactive` / `bot` toggles
  (`key="repos.{repo}.interactive"` / `bot`) are disabled, Show is enabled.
