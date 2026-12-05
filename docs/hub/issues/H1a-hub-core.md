<!--
title: Hub core: engine, extension points and status rules (Qt-free)
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: H1a
depends_on: [G0, G2]
blocks: [H1b, F1, F2, F3, F4, F5, F7, F14, T1]
-->

**Blocked by** {{G0}}, {{G2}}. Part of epic {{EPIC}} (step H1a).

## Purpose

`vscodeclaude status` decides per session and per launchable issue what happens next. The hub has to make the same decisions for every active issue of all configured repos, off the UI thread and without importing `cli`. After this issue `hub.core` builds a `HubSnapshot` from the real issue cache, `labels.json`, `config.toml` and the sessions file, and offers every extension point the feature steps plug into.

No window yet ({{H1b}}). The usable result is the **real-data probe**: an integration test that builds one snapshot from the user's own data and prints its rows, next actions and why-lines — the rows `vscodeclaude status` shows, as the hub will show them.

This is the epic's bottleneck: Wave-2 steps are written against these interfaces and start once it merges. It is Qt-free and needs no MW2, so it starts as soon as {{G0}} and {{G2}} are on `main`.

## Scope

### Core model (`hub/core/model.py`, no Qt)

The types and their fields are specified in [data-model.md](../data-model.md) (§1 keys, §3 layers and typed parts, §4.10 `RowView`, §4.11 `HubSnapshot`); H1a implements them as written there. Summary:

```python
IssueKey = tuple[str, int]                     # (repo_full_name, number); canonical spelling from the repo registry

@dataclass(frozen=True)
class Fact(Generic[T]):                         # one source's knowledge of one issue
    value: T | None                             # None without error = source found nothing
    fetched_at: datetime | None
    error: str | None = None                    # set → UI greys cells reading it (N-01)

@dataclass(frozen=True)
class PartKey(Generic[T]): name: str            # declared in the feature's source module, e.g. SESSIONS
@dataclass(frozen=True)
class CellKey(Generic[T]): name: str            # declared in the contributor's module; PINNED is declared here (F11 sets it)

@dataclass(frozen=True)
class RowFacts:
    key: IssueKey; repo: RepoRef; issue: Fact[IssueData]
    def get(self, key: PartKey[T]) -> Fact[T] | None: ...   # None = part does not apply

@dataclass(frozen=True)
class AssessContext:                            # built once per publish
    labels: LabelCatalogue; settings: Settings; repos: RepoRegistry
    me: str | None                              # get_authenticated_username(), cached per process
    links: LinkIndex                            # data-model §3 layer 2a; H1a ships it with an empty graph, F5 fills it
    memory: Mapping[IssueKey, RowMemory]        # engine-owned; pending_label, first-seen times, last build, busy
    now: datetime

class Attention(IntEnum): NONE = 0; YELLOW = 1; RED = 2; DARK_RED = 3

@dataclass(frozen=True)
class RowView:                                  # what front-ends render; fields: data-model §4.10
    key: IssueKey; repo_name: str; title: str; url: str
    selected_by: tuple[str, ...]                # row selectors that picked the row (R-15 "listed because")
    context: bool                               # not picked by the `active` selector: no next action
    status: StatusInfo | None                   # resolved once by the status contributor (overlay or labels)
    category: Literal["human_action", "bot_pickup", "bot_busy"] | None
    assignment: Literal["me", "other", "none"]
    attention: Attention; attention_reasons: tuple[str, ...]
    held: bool; hold_reasons: tuple[HoldReason, ...]
    next_action: str; why: tuple[str, ...]; inline_action: str | None
    cells: CellMap                              # values under CellKey[T]; row.cell(PINNED) -> bool | None
    priority: tuple[Any, ...]; stale: frozenset[str]
    next_to_pick: bool                          # key in links.next_to_pick (empty until F5)
    dimmed: bool                                # set by the view mode's highlight; the only row greying (D-04)
    busy: str | None

@dataclass(frozen=True)
class HubSnapshot:                              # fields: data-model §4.11
    issues: Mapping[IssueKey, IssueData]        # every cached issue of the shown repos (context facts)
    links: LinkIndex
    view_mode: ViewMode                         # scope + highlight (data-model §3)
    scope_rows: tuple[RowView, ...]             # rows of the scope before the filter stage (F8's value lists)
    rows: tuple[RowView, ...]                   # scope_rows that pass the filters; nothing else is rendered
    groups: tuple[GroupNode, ...]               # the tree every front-end renders (grouper output)
    footer: tuple[FooterItem, ...]
    repos: Mapping[str, RepoState]; sources: Mapping[str, SourceState]
    notifications: tuple[Notification, ...]; taken_at: datetime
```

Pipeline per publish (data-model §3): merge source results → update `RowMemory` → `LinkIndex` → row selectors of the view mode's scope → `assess_row` → highlight stage → filter stage → grouper → `HubSnapshot`.

`HubOptions` (`hub/core/options.py`, frozen dataclass, plain fields): `no_launch: bool`; F11 adds `minimized`. {{H1b}} builds it from the CLI.

### Extension points

All Qt-free. The Qt-side registries (`DOCKS`, `UI_EXTENSIONS`) are {{H1b}}'s.

| Point | Module | Interface | H1a registers |
|---|---|---|---|
| Fact sources | `hub/core/sources/__init__.py` (`SOURCES`) | `FactSource` protocol: `name`, `cost: Literal["github", "local"]`, `interval: timedelta`, `enabled(settings) -> bool`, `poll(ctx: PollContext) -> SourceResult`. `PollContext` = repos, settings, current snapshot, `full: bool`. `SourceResult` = `facts: dict[IssueKey, Fact[T]]` under the source's own `PartKey[T]`, `issues: dict[IssueKey, IssueData] \| None` (context facts; `issue_cache` only), `global_facts` under footer `PartKey`s, `repo_fetched: dict[str, datetime]`. Sources never change GitHub, Jenkins or sessions; the only files they write are the shared caches they refresh. | `issue_cache`, `sessions` |
| Row selectors | `hub/core/rows/__init__.py` (`ROW_SELECTORS`) | `RowSelector(name, order, scopes: frozenset[Scope], select(snapshot_issues, ctx) -> set[IssueKey])`: which cached issues become rows; the engine runs only the selectors whose `scopes` contain the view mode's scope. A row not picked by `active` is a context row (`RowView.context`). Selectors read `snapshot.links`; the names of the selectors that picked a row go into `RowView.selected_by`. | `active` (every scope: open past status 01, status 01 assigned to me, every tracked session's issue incl. closed); `all_open` (scope `all`: every open cached issue of the shown repos) |
| View modes | `hub/core/view_modes.py` (`VIEW_MODES`) | `ViewMode(id, label, order, scope: Literal["active", "groups", "all"], highlight: Literal["colours", "active", "next"])` (data-model §3, D-04). The choice is saved in `hub.json` `view_mode`; an unknown saved id falls back to Active. The highlight stage implements all three highlights (`next` reads `links.next_to_pick`, empty until F5). | Active (`active` + `colours`), All (`all` + `colours`) |
| Cycles | `hub/core/cycles/__init__.py` (`CYCLES`) | `Cycle` protocol: `name`, `interval: timedelta`, `toggle: Literal["interactive", "bot"]`, `run(ctx: CycleContext) -> CycleResult`. `CycleContext` = enabled repos, options, settings, current snapshot, `stop: threading.Event`. The engine computes the enabled repo set by one rule (D-28: global `launch.<toggle>`, no `--no-launch`, `repos.<name>.show` and `repos.<name>.<toggle>`) and calls `run` once per interval with it; it skips the run when the set is empty, never runs a cycle twice at once, and sets `stop` on `stop()` or when the toggle goes off. `CycleResult(log_lines, refresh: tuple[source names], label_writes)`. | none (F1, F4 register) |
| Row assessment | `hub/core/assess/__init__.py` (`CONTRIBUTORS`) | `RowContributor` protocol: `name`, `order: int`, `contribute(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None`. Pure; `assess_row()` applies them by `order`; attention is the max, `why` lines append. | `status` (100: resolves the status once, `RowMemory.pending_label` else cached labels; every later contributor reads the resolved status), `next_action` (300) |
| Columns | `hub/core/columns/__init__.py` (`COLUMNS`) | `ColumnSpec(id, header, order, width, default_visible: bool, text: RowView → str, sort_key, background → hex \| None, tooltip → str \| None, double_click: action id \| None, filter_values: RowView → Iterable[str] \| None)`. Pure, table-tested without a display; `hub.ui` only maps them to Qt roles. | Issue, Title, Repo, Status, Next Action |
| Actions | `hub/core/actions/__init__.py` (`ACTIONS`) | `Action(id, label, order, scope: "row" \| "global", applies(row \| None, snapshot) -> bool, run(ctx, row) -> ActionResult, inline: bool, confirm: str \| None, long_running: bool = False)`. `run` executes on a worker thread; `long_running` actions (e.g. F9's merge, which can wait minutes for CodeQL) run on a separate single-thread executor so they never starve sources; `ActionResult(ok, message, refresh: tuple[source names])`. {{H1b}} renders the context menu (every applicable action, registry order) and the inline button (the applicable `inline` action with the lowest `order`). | `refresh`, `full_refresh` |
| Toolbar, menus | `hub/core/ui_registry.py` (`TOOLBAR_TOGGLES`, `MENU_ENTRIES`) | `ToolbarToggle(id, label, order, key: hub.json path)` — global checkboxes next to the filters; `MenuEntry(menu, id, label, order, action id)`. Qt-free; {{H1b}} renders them. | Show bot / human / unassigned toggles; Refresh, Full refresh entries |
| Grouping | `hub/core/groups.py` (`GROUPER`) | `Grouper` protocol: `group(rows: Sequence[RowView], links: LinkIndex) -> list[GroupNode]`; `GroupNode(key: GroupKey, label, row: RowView \| None, children: list[RowView], summary: str \| None)` with a key stable across snapshots (data-model §1). One level deep; stored in `HubSnapshot.groups`. Sorting applies within each group and among top-level nodes. After any grouper, the engine lifts rows whose `PINNED` cell is set into a top "Favourites" group (nothing sets it until F11). | `FlatGrouper` (every row top-level); F5 replaces it |
| Repo settings | `hub/core/settings_ui.py` (`REPO_SETTINGS`) | `RepoSetting(id, label, order, kind: "toggle" \| "readonly" \| "link" \| "button", key: hub.json path \| None, value: (repo, settings) -> Any, action id \| None)`. {{H1b}} builds the repo settings dialog from the list. | Show (`repos.<name>.show`); F1 adds Launch interactive / `auto_merge`, F4 Launch bot, F12 extras |
| Footer | `hub/core/footer/__init__.py` (`SEGMENTS`) | `FooterSegment(id, order, render(snapshot) -> FooterItem \| None)`; `FooterItem(text, tooltip, attention)`. | `last_fetch`, `engine_state` |
| Log handlers | `hub/core/log_handlers.py` (`LOG_HANDLERS`) | `LogHandlerSpec(id, factory(settings) -> logging.Handler)`; `build_engine` attaches every registered handler to the root logger. | none ({{H1b}} the rotating `hub.log`, F6 the ring buffer) |
| Poll interval | `hub/core/engine.py` | `IntervalPolicy` protocol: `interval_for(source, snapshot) -> timedelta \| None` (`None` = paused). Default returns `source.interval`. | default policy |
| Settings | `hub/core/settings.py` | `SettingsStore.get(key, default)` / `update(key, fn)`; each feature owns one top-level key of `hub.json`; unknown keys survive a save; atomic write. Toggle schema (D-28): `repos.<name>` = `{show, interactive, bot}` (show defaults on, the others off), `launch` = `{interactive, bot}` (off). | `view_mode`, `filters`, `column_filters`, `repos`, `launch` |

A feature registers by adding its module and one entry to the list; `order` fixes position, so parallel steps don't conflict.

### Engine (`hub/core/engine.py`)

- `HubEngine(sources, cycles, contributors, grouper, actions, segments, settings, on_snapshot, interval_policy, executor=None, clock=...)`; `start()`, `stop()`, `refresh(source=None, full=False) -> Future`, `run_action(action_id, key=None) -> Future[ActionResult]`, `set_filters(filters, column_filters)` and `set_view_mode(mode_id)` (both saved to `hub.json`), `snapshot` property.
- One scheduler thread submits due sources and cycles to a `ThreadPoolExecutor` (≈4 workers); neither runs twice at once; `long_running` actions use a separate single-thread executor. Each result is merged under a lock; then row selectors → `assess_row` → highlight stage → filter stage → grouper, and the new `HubSnapshot` goes to `on_snapshot` (D-18). Filter and view-mode changes re-run these stages without a poll. **Cost rule** (data-model §3): every row of the scope gets the cheap contributors; expensive sources (PR health, Jenkins builds, sessions) cover only rows the `active` selector picks, in every mode; All adds no GitHub call. Failures set `Fact.error` / `SourceState.last_error`; old facts stay.
- `GitHubRateLimitError` (via `workflow_utils.rate_limit.as_rate_limit`) from a `github` source pauses all `github` sources until `reset_at` (5 min if unknown) and logs `log_rate_limit_stop` once.
- **Wiring lives in `hub.core`** (D-24): a factory `build_engine(options: HubOptions, on_snapshot, *, settings_path=None) -> HubEngine` (e.g. `hub/core/app.py`) attaches the `LOG_HANDLERS`, loads `hub.json` and builds the engine from the registries. {{H1b}} adds the single-instance lock to it as an opt-in keyword `single_instance: bool = False`: `run_hub` passes `True`; the probe and every test leave it off, so they run next to a live hub. `options` reaches cycles through `CycleContext.options`, so F1 / F4 can honour `no_launch`. A Textual front end reuses the factory.

### Sources and assessment

- **`issue_cache`** (GitHub, default 3 min, D-08): per shown repo (`repos.<name>.show`; Show off = paused, D-28), G2's `build_cached_issues_by_repo` with session issue numbers as `additional_issues`; `full=True` → `force_refresh=True`; last fetch from `get_issue_cache_last_checked`. `get_all_cached_issues` swallows non-rate-limit errors and returns the stale cache, so a repo counts as stale when its `last_checked` is older than 3 × the poll interval (data-model §5.4); there is no per-repo error text. Returns every cached issue as context facts (`SourceResult.issues`). Launch preview: the eligible-issue / untrusted-key part of G2's `collect_status` (unchanged; cost: one uncached body-trust GraphQL call per launchable issue without a session, as `vscodeclaude status` today). The repo registry is rebuilt when `config.toml`'s mtime changes (checked at each poll; G-15).
- **`active` row selector**: open issues past status 01, status-01 issues assigned to me (`get_authenticated_username`), and every session issue `status_rows` lists (closed ones included, so cleanup stays visible).
- **Repo registry** `hub/core/repos.py` (data-model §1): one `RepoRef` per configured repo; every source maps section names and `owner/repo` through it.
- **`sessions`** (local, 10 s): G2's strict sessions loader (raises on a read or parse error → `Fact.error`, never an empty store) + `build_assessments(sessions, cached_issues_by_repo, fetch_missing=False, decision_log_level=logging.DEBUG)` (G2) from the current snapshot's issue facts, which include every session issue; a missing one gives unknown facts, never a GitHub call. DEBUG keeps the per-session decision line out of `hub.log` at a 10 s cadence (the CLI keeps INFO). Part `SESSIONS: PartKey[tuple[SessionPart, ...]]`; 2+ sessions for one issue (folders in `.to_be_deleted` not counted) → dark red reason. Read-only: never `apply_assessments`.
- **`status` contributor**: resolves the status once (data-model §4.3): `RowMemory.pending_label` if set, else the cached `status-*` labels; `StatusInfo` from `labels.json` (colour, description, category), loaded once into the label catalogue (`load_labels_config` re-reads the file on every call); 2+ or unknown status labels → `None` plus a dark red reason. `category` and `assignment` (`me` / `other` / `none`) are separate fields; the Show bot / human / unassigned filters combine them.
- **`next_action` contributor**: reuses G2's `status_rows` (the row and next-action rules extracted from `display_status_table`); new: hub wording next to `ACTION_DISPLAY`, bot rows "bot: waiting" / "bot: running". `why` = `SessionAssessment.to_explain()` lines plus Folder, Git and VS Code state (D-03).
- **`all_open` row selector** (scope `all`): every open cached issue of the shown repos, as context rows.
- **Highlight stage** `hub/core/view_modes.py` (pure): `apply_highlight(rows, mode, links)` sets `RowView.dimmed` (`colours` none; `active` the context rows; `next` rows outside `links.next_to_pick`). The only source of row greying (D-04).
- **Filter stage** `hub/core/filters.py` (pure): `apply_filters(rows, filters, column_filters, columns) -> tuple[RowView, ...]` drops rows failing Show bot / human / unassigned or `row_passes(row, column_filters, columns)` (excluded values per column, `hub.json` `column_filters`, via `ColumnSpec.filter_values`; F8 adds the UI that edits them). Filters hide, never grey (D-04). Rows with the `PINNED` cell skip the Show filters. Input goes to `HubSnapshot.scope_rows`, output to `rows`.

### Testing (architecture §8)

- Table tests for `assess_row`, row selectors per scope, `apply_highlight`, `apply_filters` / `row_passes`, `FlatGrouper`, the cycle repo-set rule, and every column's text / colour / tooltip / sort key / filter values.
- Shared core fixtures in `tests/hub/conftest.py`, used by every later step: snapshot builder, fake engine delivering scripted snapshots, fake action runner.
- Front-end independence: a minimal fake front end drives `build_engine` through `on_snapshot` and `run_action` only.
- **Real-data probe** `tests/hub/test_real_data_probe.py`, marker `hub_probe_integration` (registered in `pyproject.toml`, excluded from the fast run in `.claude/CLAUDE.md` and `.github/workflows/ci.yml`; not run in CI): `build_engine` with the user's `config.toml`, `labels.json`, sessions file and issue cache, a temporary `hub.json` (the user's is never written), `no_launch=True` and no single-instance lock; one publish (one issue-cache poll per shown repo, as `vscodeclaude status`); prints one line per row (issue, repo, status, next action, `selected_by`) with its why-lines, then the footer. Skipped without a `config.toml`. Asserts only that the publish completes and no source reports an error.

### Proposed plan steps

1. Core model, `HubOptions`, settings store with the toggle schema, the extension-point protocols and empty registries, view modes Active / All with the scope and highlight mechanism, `assess_row`, highlight and filter stages, `FlatGrouper`. Table tests.
2. Engine: scheduler, executors, callback, action futures, cycle repo-set rule, error and rate-limit pause; `build_engine` factory with `LOG_HANDLERS`. Tests with fake sources and clock; front-end independence test.
3. `issue_cache` and `sessions` sources, repo registry, `active` and `all_open` row selectors, `status` / `next_action` contributors, column specs, refresh actions, footer segments; shared fixtures.
4. Real-data probe and its marker.

## Requirements covered

- R-01, R-02, R-03 — active issues of shown repos; Show bot / human / unassigned (rules and filter stage).
- R-04 — filters hide rows; only the view mode greys. R-05 — view modes Active and All, scope / highlight mechanism (F5 adds the two group modes).
- R-11 — status number, name, colour, description (column spec). R-15 — why lines. R-16 — last fetch per repo (data and footer segment).
- R-60 — toggle schema, Show entry and the Show-off-pauses rule (Launch entries registered by F1 / F4).
- R-70, R-73 — shared cache, regular poll, incremental and full refresh.
- N-01 (engine never blocks its caller; failures grey, old facts stay), N-03, N-06.

## Out of scope

The window, `mcp-coder hub`, the `hub` extra, rendering, persistence of sort / widths / geometry, log file, single instance, Open config / Run verify ({{H1b}}). Launching and its toggle entries (F1), Jenkins (F2), PR column and attention rules (F3), bot dispatch (F4), work groups and the group view modes (F5), log view (F6), Issue / Status double-click actions (F7), column filter UI (F8), rate-limit budget (F14).

## Acceptance criteria

- [ ] The core types (`IssueKey`, `Fact`, `PartKey` / `CellKey`, `RowFacts`, `AssessContext`, `RowMemory`, `RowView`, `GroupNode`, `HubSnapshot`) match [data-model.md](../data-model.md) field for field; any deviation is changed in data-model.md in the same PR. No `Mapping[str, Any]` payloads in `hub.core` signatures.
- [ ] Nothing under `hub/` imports Qt; `lint-imports` and `tach check` pass with {{G0}}'s contracts unchanged.
- [ ] The real-data probe prints, for the user's data, every row `vscodeclaude status` shows with the same next action (both from G2's `status_rows`), plus Folder / Git / VS Code in the why-lines; it writes nothing to the user's `hub.json`.
- [ ] An unreadable sessions file sets `Fact.error` on the session parts; no row turns into "Create and start" because of it.
- [ ] A fake cycle registered in a test runs once per interval with exactly the repos the D-28 rule enables; `no_launch=True` empties every cycle's repo set; a repo with Show off is not polled.
- [ ] A fake row selector, action, toolbar toggle, menu entry, repo setting, footer segment and log handler registered in tests appear in the snapshot / registries without a change to H1a code.
- [ ] A fake `ViewMode` with each highlight (`colours`, `active`, `next` with a stubbed `next_to_pick`) dims exactly the expected rows; no other code path sets row greying. Switching the view mode re-publishes without a poll; All lists every open cached issue of the shown repos with no extra GitHub call, context rows get no next action, and PR, Jenkins and session sources still cover only Active rows.
- [ ] Filters drop bot / human / unassigned rows in the core (never greyed); a `PINNED` row skips them and lands in the Favourites group.
- [ ] A hanging or failing fake source never blocks `run_action` or a publish; its facts grey (`Fact.error`); a repo whose `last_checked` stops moving is marked stale.
- [ ] `hub.core` has unit tests without a display, including the column render functions and the front-end independence test; shared fixtures exist in `tests/hub/conftest.py`.

## Decisions

- Applied: D-03 (columns), D-04 (view modes; filters hide, highlight greys), D-08 (intervals in code), D-14 (`hub.json`), D-18 (threads + callback), D-24 (wiring in `hub.core`), D-28 (toggle schema, cycle repo set), D-90 (UI-free core), D-94 (reuse), D-97 (extension points).
- To settle in analysis: issue-cache poll default; whether `get_authenticated_username` is cached per process (else pass it in); hub wording for each `SessionAction`, including SKIP "confirming next run" while Launch interactive is off (`last_active` advances only through `apply_assessments`, i.e. F1's cycle, so a RESTART / DELETE preview must not read like a stuck session).

## Dependencies / references

- Read first: docs/hub/data-model.md (types and fields), docs/hub/requirements.md (§6, §7), docs/hub/architecture.md (§2 contracts, §3 core model and extension points, §4 runtime, §5 persistence, §8 testing).
- Epic {{EPIC}}; depends on {{G0}} (packages, contracts), {{G2}} (orchestration, `collect_status`, `status_rows`, `fetch_missing`, `decision_log_level`); blocks {{H1b}}, {{F1}}, {{F2}}, {{F3}}, {{F4}}, {{F5}}, {{F7}}, {{F14}}, {{T1}}.
