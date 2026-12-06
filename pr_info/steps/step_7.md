# Step 7 — Columns, refresh actions, footer segments, toolbar toggles, menu entries, Show repo setting

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`), plus issue #1569's "Columns", "Actions", "Toolbar, menus", "Repo settings" and "Footer" rows. Steps 1–6 are merged. Implement step 7 only, test first: every render function is a pure function of a `RowView` / `HubSnapshot` and is table-tested without a display. In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used, and drop entries whose names step 7 now uses. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

- New: `src/mcp_coder/hub/core/columns/basic.py`, `actions/refresh.py`, `footer/basic.py`
- Extend: `columns/__init__.py`, `actions/__init__.py`, `footer/__init__.py`, `ui_registry.py`, `settings_ui.py`
- Modify: `vulture_whitelist.py` (the "Hub core — slots for later steps" section started in step 1: entries for this step's unused slots; entries now used removed)
- Tests (under `tests/hub/core/`, mirroring the source tree; `__init__.py` in `tests/hub/core/columns/`, `actions/`, `footer/`): `columns/test_basic.py`, `actions/test_refresh.py`, `actions/test_base.py` (`applicable_actions`), `footer/test_basic.py`, `test_ui_registry.py`, `test_settings_ui.py`

## WHAT

### `columns/basic.py`

```python
NEXT_ACTION_PARTS = frozenset({ISSUE, SESSIONS.name, LAUNCH_PREVIEW.name, STATUS_ROWS.name, ME.name})
ISSUE_COLUMN = ColumnSpec("issue", "Issue", 10, 70, True, frozenset({ISSUE}), text=_issue_text, sort_key=lambda r: r.key, background=_none, tooltip=lambda r: r.url)
TITLE_COLUMN = ColumnSpec("title", "Title", 20, 360, True, frozenset({ISSUE}), text=lambda r: r.title, sort_key=lambda r: r.title.casefold(), background=_none, tooltip=lambda r: r.title)
REPO_COLUMN = ColumnSpec("repo", "Repo", 30, 120, True, frozenset(), text=lambda r: r.repo_name, sort_key=lambda r: r.repo_name, background=_none, tooltip=lambda r: r.key[0])
STATUS_COLUMN = ColumnSpec("status", "Status", 40, 180, True, frozenset({ISSUE}), text=_status_text, sort_key=_status_sort, background=_status_bg, tooltip=_status_tip)
NEXT_ACTION_COLUMN = ColumnSpec("next_action", "Next Action", 50, 260, True, NEXT_ACTION_PARTS, text=_next_text, sort_key=lambda r: r.next_action, background=_none, tooltip=_next_tip)
```

### `actions/refresh.py`

```python
REFRESH = Action("refresh", "Refresh", 10, "global", applies=_always, run=_refresh)              # refresh={"issue_cache": False}
FULL_REFRESH = Action("full_refresh", "Full refresh", 20, "global", applies=_always, run=_full)   # refresh={"issue_cache": True}
```
(`sessions` follows `issue_cache` through `after=`; no busy label.)

### `actions/base.py` (extend)

```python
def applicable_actions(actions: Sequence[Action], *, row: RowView | None, repo: RepoName | None,
                       snapshot: HubSnapshot, scope: ActionScope) -> list[Action]
    # actions of that scope, registry order, whose applies(row, repo if scope == "repo" else None, snapshot) is True
```
H1b builds the context menu from it; `applies` receives the target repo only for `repo` actions.

### `footer/basic.py`

```python
LAST_FETCH = FooterSegment("last_fetch", 10, render_last_fetch)
ENGINE_STATE = FooterSegment("engine_state", 20, render_engine_state)
def render_last_fetch(snapshot: HubSnapshot) -> FooterItem | None
def render_engine_state(snapshot: HubSnapshot) -> FooterItem | None
```

### `ui_registry.py`

```python
TOOLBAR_TOGGLES = [ToolbarToggle("show_bot", "Show bot", 10, "filters.show_bot"),
                   ToolbarToggle("show_human", "Show human", 20, "filters.show_human"),
                   ToolbarToggle("show_unassigned", "Show unassigned", 30, "filters.show_unassigned")]
MENU_ENTRIES = [MenuEntry("View", "refresh", "Refresh", 10, "refresh"),
                MenuEntry("View", "full_refresh", "Full refresh", 20, "full_refresh")]
def apply_toggle(engine: "HubEngine", toggle: ToolbarToggle, value: bool) -> Future[None] | None
```

### `settings_ui.py`

```python
SHOW = RepoSetting("show", "Show", 10, "toggle", "repos.{repo}.show",
                   value=lambda repo, settings, snapshot: settings.get(f"repos.{repo}.show"),
                   tooltip="Poll this repo and list its issues")
REPO_SETTINGS = [SHOW]
def setting_key(setting: RepoSetting, repo: RepoName) -> str | None    # "{repo}" filled in; None for key None
```

## HOW

- `columns/basic.py` imports the part keys from `sources/sessions.py`, `sources/issue_cache.py` and `publish.STATUS_ROWS`.
- `ui_registry.py` imports `HubEngine` only under `TYPE_CHECKING` (no runtime cycle); `Filters` from `filters.py`.
- Registry lists: `COLUMNS = [ISSUE_COLUMN, TITLE_COLUMN, REPO_COLUMN, STATUS_COLUMN, NEXT_ACTION_COLUMN]`, `ACTIONS = [REFRESH, FULL_REFRESH]`, `SEGMENTS = [LAST_FETCH, ENGINE_STATE]`.

## ALGORITHM

Status / Next Action render:
```
_status_text: row.status.name.removeprefix("status-") if row.status else ("?" if row.attention_reasons else "")
_status_bg:   f"#{row.status.color}" if row.status else None
_status_tip:  row.status.description if row.status else "\n".join(row.attention_reasons) or None
_status_sort: row.status.short if row.status else ""
_next_text:   row.busy or row.next_action
_next_tip:    "\n".join([*row.why, *row.attention_reasons, f"listed because: {', '.join(row.selected_by)}"])
```

Footer:
```
render_last_fetch: lines = [f"{name}: {state.last_fetched:%H:%M}" or "never" + (" (stale)" / f" — {state.error}")] per repo
                   attention RED if any error, YELLOW if any stale, else NONE; text "Last fetch " + short summary; None without repos
render_engine_state: config_error → FooterItem("config error", error, DARK_RED)
                     paused_until → FooterItem(f"GitHub paused until {t:%H:%M}", …, RED)
                     sources with last_error → FooterItem(f"{n} source error(s)", lines, YELLOW); else None
```

`apply_toggle`:
```
if toggle.key.startswith("filters."):
    f = Filters.from_settings(engine.settings.snapshot()); f = replace(f, **{toggle.key.split(".", 1)[1]: value})
    return engine.set_filters(f)                     # filter stage re-runs, no poll
engine.settings.update(toggle.key, lambda _old: value); return None
```

## DATA

- Every H1a column declares `parts`; Next Action's `parts` include `launch_preview` and `status_rows`.
- `FULL_REFRESH.run(ctx, None).refresh == {"issue_cache": True}`.

## Tests (write first; paths relative to `tests/hub/core/`)

- `columns/test_basic.py`: table per column for text / background / tooltip / sort key over rows with a known status, no status, 2+ labels, busy, context; every column's `parts` as listed (`issue` in Issue / Title / Status; Next Action contains `launch_preview` and `status_rows`); `COLUMNS` ordered by `order`.
- `actions/test_base.py`: `applicable_actions` passes the repo to a fake `repo` action's `applies` and `None` to row / global actions, keeps registry order.
- `actions/test_refresh.py`: `refresh` / `full_refresh` results (`{"issue_cache": False}` / `{"issue_cache": True}`); through an engine with a fake `issue_cache`-named source, `run_action("full_refresh")` makes the source poll with `PollContext.full is True`.
- `footer/test_basic.py`: `last_fetch` with fetched / never / stale / error repos; `engine_state` for config error, pause, source errors, healthy (`None`); a fake segment registered via monkeypatch appears in `snapshot.footer`.
- `test_ui_registry.py`: the three Show toggles and two menu entries exist; `apply_toggle` on a `filters.*` toggle calls `set_filters` and re-publishes without a poll; a fake toggle under another key writes through `engine.settings`; `ToolbarToggle` with and without `tooltip`; fake toggle / menu entry added via monkeypatch are listed.
- `test_settings_ui.py`: Show's `value` reads `repos.<name>.show` (default True); `setting_key` fills `{repo}`; a fake `RepoSetting` of each kind (`toggle`, `readonly`, `link`, `button`, `text`) registers via monkeypatch and its `value` receives the repo, the settings and the current snapshot; with and without `tooltip`.
