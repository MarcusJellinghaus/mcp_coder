# Step 1 — Core model, settings store, label catalogue, registry types, protocols, empty registries

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), plus issue #1569's "Core model" and "Extension points" sections and `docs/hub/data-model.md` §1, §3, §4.10, §4.11. Implement step 1 only, test first: write the tests listed below, then the code until they pass. No engine, no sources, no Qt. In this same step, add `vulture_whitelist.py` entries (section "Hub core — slots for later steps") for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

Create under `src/mcp_coder/hub/core/`:
`repos.py`, `labels.py`, `options.py`, `settings.py`, `memory.py`, `model.py`, `results.py`, `links.py`, `ui_registry.py`, `settings_ui.py`, `log_handlers.py`,
`sources/__init__.py`, `sources/base.py`, `cycles/__init__.py`, `cycles/base.py`, `rows/__init__.py`, `rows/base.py`, `assess/__init__.py`, `assess/base.py`, `columns/__init__.py`, `columns/base.py`, `actions/__init__.py`, `actions/base.py`, `footer/__init__.py`, `footer/base.py`.

Tests (mirroring the source tree; `__init__.py` in each new test folder): `tests/hub/core/__init__.py`, `tests/hub/core/test_settings.py`, `tests/hub/core/test_model.py`, `tests/hub/core/test_labels.py`, `tests/hub/core/test_repos.py`, `tests/hub/core/test_links.py`.

## WHAT

### `repos.py` (no `hub.core` imports — leaf)

```python
RepoName = NewType("RepoName", str)

@dataclass(frozen=True)
class RepoRef:
    name: RepoName; full_name: str; repo_url: str; executor_job_path: str | None
    order: int; auto_merge: bool; update_issue_labels: bool; post_issue_comments: bool

@dataclass(frozen=True)
class RepoRegistry:
    refs: tuple[RepoRef, ...] = ()
    errors: Mapping[RepoName, str] = field(default_factory=dict)   # repos with a registry error (no RepoRef)
    def by_name(self, name: str) -> RepoRef | None
    def by_full_name(self, full_name: str) -> RepoRef | None        # casefolded lookup
    def canonical_key(self, full_name: str, number: int) -> tuple[str, int] | None   # registry spelling
```
(`RegistryLoader` follows in step 5.)

### `labels.py` (leaf)

```python
@dataclass(frozen=True)
class StatusInfo:
    name: str; internal_id: str; short: str; color: str; description: str
    category: Literal["human_action", "bot_pickup", "bot_busy"] | None; default: bool

@dataclass(frozen=True)
class LabelCatalogue:
    statuses: Mapping[str, StatusInfo]          # by label name
    default_status: str | None                  # name of the `default: true` label
    ignore_labels: tuple[str, ...] = ()
    def status(self, name: str) -> StatusInfo | None

def load_label_catalogue() -> LabelCatalogue   # load_labels_config(get_labels_config_path())
def catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue   # pure, used by tests with fixture dicts
```
`short = name.split(":")[0].removeprefix("status-")`.

### `options.py`

`@dataclass(frozen=True) class HubOptions: no_launch: bool = False`

### `settings.py`

```python
DEFAULTS = {"view_mode": "active",
            "filters": {"show_bot": True, "show_human": True, "show_unassigned": True},
            "launch": {"interactive": False, "bot": False},
            "repos": {"*": {"show": True, "interactive": False, "bot": False}}}

@dataclass(frozen=True)
class Settings:                                   # immutable snapshot
    data: Mapping[str, Any]                       # deep copy, read-only views
    def get(self, path: str, default: Any = None) -> Any   # dotted path; saved value, else DEFAULTS (repos.<name>.x → repos.*.x), else default

def default_settings_path() -> Path               # get_user_app_data_dir("mcp_coder") / "hub.json"

class SettingsStore:
    def __init__(self, path: Path) -> None
    def get(self, path: str, default: Any = None) -> Any
    def snapshot(self) -> Settings
    def update(self, path: str, fn: Callable[[Any], Any], *, notify: bool = True) -> None
    def set_on_change(self, callback: Callable[[str, Any, Any], None] | None) -> None   # (path, old, new)
```

### `memory.py`

```python
BuildKey = tuple[str, int]
@dataclass(frozen=True)
class PendingLabel: label: str; build: BuildKey | None = None; build_end: datetime | None = None
@dataclass(frozen=True)
class RowMemory:
    status_first_seen_at: tuple[str | None, datetime] | None = None   # (resolved status name, first seen)
    pending_label: PendingLabel | None = None
    refreshed_at: datetime | None = None
    last_build: BuildInfo | None = None          # mcp_coder.jenkins_operations.models.BuildInfo
    busy: str | None = None
```

### `model.py`

Re-exports `RepoName`, `RepoRef` (repos), `StatusInfo` (labels). Defines, field for field as in the issue's "Core model" block and data-model §3 / §4.10 / §4.11:

- `IssueKey = tuple[str, int]`, `GroupKey = IssueKey`, `T = TypeVar("T")`, `ISSUE = "issue"` (reserved part name).
- `Fact[T]`, `PartKey[T]`, `CellKey[T]` (frozen, generic).
- `RowFacts(key, repo, issue: Fact[IssueData], _parts: Mapping[str, Fact[Any]] = field(default_factory=dict, repr=False))` with `get(key: PartKey[T]) -> Fact[T] | None` (`_parts` is private storage, not a public field).
- `Attention(IntEnum)`, `HoldReason(text: str)`.
- `CellMap` (frozen; `values: Mapping[str, object]`; `get(key: CellKey[T]) -> T | None`).
- `LinkIndex` — all six fields with empty defaults.
- `Scope = Literal["active", "groups", "all"]`, `Highlight = Literal["colours", "active", "next"]`, `ViewMode(id, label, order, scope, highlight)`.
- `RowView` (all fields of the issue's block), `GroupNode(key, label, row, children: list[RowView], summary)`, `FooterItem(text, tooltip, attention)`.
- `RepoState(last_fetched: datetime | None = None, stale: bool = False, paused: bool = False, error: str | None = None)`.
- `SourceState(last_ok=None, last_error: str | None = None, next_due=None, running=False, last_started=None)` — `last_error` is the latest run's error, `None` after a successful run.
- `CycleState(running=False, last_run=None, last_error=None, paused_until=None)`.
- `AssessContext(labels, repos, options, settings: Settings, me, links, status_rows: Mapping[IssueKey, StatusRow], memory: Mapping[IssueKey, RowMemory], global_facts: Mapping[PartKey[Any], Fact[Any]], now)`; `StatusRow` from `mcp_coder.workflows.vscodeclaude.types`.
- `HubSnapshot(issues, global_facts, links, view_mode, scope_rows, rows, groups, footer, repos, sources, cycles, taken_at, paused_until: datetime | None = None, config_error: str | None = None)` + `empty_snapshot(view_mode: ViewMode, now: datetime) -> HubSnapshot`.

### `results.py`

```python
MemoryUpdate = Callable[[RowMemory], RowMemory]

@dataclass(frozen=True)
class SourceResult:
    facts: Mapping[IssueKey, Fact[Any]] = {}             # stored under the source's name
    issues: Mapping[IssueKey, Fact[IssueData]] = {}
    removed_issues: frozenset[IssueKey] = frozenset()
    global_facts: Mapping[PartKey[Any], Fact[Any]] = {}
    repo_fetched: Mapping[RepoName, datetime] = {}       # these repos' issue sets are replaced
    repo_errors: Mapping[RepoName, str] = {}             # RepoState error, previous issues kept + Fact.error
    memory: Mapping[IssueKey, MemoryUpdate] = {}

@dataclass(frozen=True)
class CycleResult: facts; global_facts; log_lines: tuple[str, ...]; refresh: tuple[str, ...]; memory; issues; removed_issues; rate_limit: GitHubRateLimitError | None = None

@dataclass(frozen=True)
class ActionResult: ok: bool; message: str = ""; refresh: Mapping[str, bool] = {}; memory = {}; issues = {}; removed_issues = frozenset(); payload: object | None = None

class RefreshOutcome(Enum): DONE = "done"; PAUSED = "paused"; ERROR = "error"
```
(use `field(default_factory=dict)` for mapping defaults.)

### Registry base modules (types only) and `__init__.py` lists

| Module | Types | List in `__init__.py` (this step) |
|---|---|---|
| `sources/base.py` | `FactSource` Protocol (`name`, `cost: Literal["github","local"]`, `interval: timedelta`, `after: tuple[str, ...]`, `enabled(settings: Settings) -> bool`, `poll(ctx: PollContext) -> SourceResult`); `PollContext(repos: RepoRegistry, settings: Settings, snapshot: HubSnapshot, active_keys: frozenset[IssueKey], full: bool)` | `SOURCES: list[FactSource] = []` |
| `cycles/base.py` | `Cycle` Protocol (`name`, `cost`, `interval`, `toggle: Literal["interactive","bot"]`, `run(ctx) -> CycleResult`); `CycleContext(repos: tuple[RepoName, ...], registry, options, settings, snapshot, stop: threading.Event)` | `CYCLES: list[Cycle] = []` |
| `rows/base.py` | `RowSelector(name, order, scopes: frozenset[Scope], select: Callable[[Mapping[IssueKey, IssueData], Mapping[IssueKey, RowFacts], Mapping[str, frozenset[IssueKey]], AssessContext], set[IssueKey]])` | `ROW_SELECTORS: list[RowSelector] = []` |
| `assess/base.py` | `RowContributor` Protocol (`name`, `order`, `contribute(facts, ctx, draft) -> None`); `RowDraft` (mutable dataclass, see step 2) | `CONTRIBUTORS: list[RowContributor] = []` |
| `columns/base.py` | `ColumnSpec(id, header, order, width, default_visible, parts: frozenset[str], text, sort_key, background, tooltip, double_click: str \| None = None)` | `COLUMNS: list[ColumnSpec] = []` |
| `actions/base.py` | `ActionScope = Literal["row","global","repo"]`; `ActionContext(options, settings, registry, snapshot, repo: RepoName \| None)`; `Action(id, label, order, scope, applies: Callable[[RowView \| None, RepoName \| None, HubSnapshot], bool], run: Callable[[ActionContext, RowView \| None], ActionResult], inline: bool = False, confirm: Callable[[RowView \| None], str \| None] \| None = None, busy_label: str \| None = None)` | `ACTIONS: list[Action] = []` |
| `footer/base.py` | `FooterSegment(id, order, render: Callable[[HubSnapshot], FooterItem \| None])` | `SEGMENTS: list[FooterSegment] = []` |
| `links.py` | `LinkIndexBuilder = Callable[[LinkIndex, Mapping[IssueKey, IssueData], LabelCatalogue, RepoRegistry], LinkIndex]`; `build_links(builders, issues, catalogue, registry) -> LinkIndex` | `LINK_INDEX_BUILDERS: list[LinkIndexBuilder] = []` |
| `ui_registry.py` | `ToolbarToggle(id, label, order, key, tooltip=None)`, `MenuEntry(menu, id, label, order, action_id)` | `TOOLBAR_TOGGLES = []`, `MENU_ENTRIES = []` |
| `settings_ui.py` | `RepoSettingKind = Literal["toggle","readonly","link","button","text"]`; `RepoSetting(id, label, order, kind, key: str \| None, value: Callable[[RepoName, Settings, HubSnapshot], Any], tooltip=None)`; `key` may contain `{repo}` | `REPO_SETTINGS = []` |
| `log_handlers.py` | `LogHandlerSpec(id, order, factory: Callable[[Settings], logging.Handler])`; `build_log_handlers(specs, settings) -> dict[str, logging.Handler]` (sorted by `order`, insertion-ordered) | `LOG_HANDLERS = []` |

All registry dataclasses are `frozen=True`. Name clash: `mcp_coder.utils.toolkit.ActionResult` exists — import the hub's `ActionResult` only from `mcp_coder.hub.core.results`, never by a bare star import.

## HOW

- `hub.core` imports only `workflows`, `jenkins_operations`, `workflow_utils`, `mcp_workspace_github`, `utils`, `config` — never `cli`, Qt, `hub.ui`.
- `IssueData` and `GitHubRateLimitError` come from `mcp_coder.mcp_workspace_github`; `load_labels_config`, `get_labels_config_path` from `mcp_coder.config.label_config`; `get_user_app_data_dir` from `mcp_coder.utils.user_app_data`.

## ALGORITHM

`Settings.get(path, default)`:
```
node = data; walk path parts; if every part found → return node
parts = path.split("."); if parts[0] == "repos" and len(parts) >= 3: parts[1] = "*"
walk DEFAULTS with parts; found → return it; else return default
```

`SettingsStore` load / save:
```
load: missing file → {}; json error / OSError / non-dict → {} and corrupt = True (log warning)
update(path, fn): old = get(path); new = fn(old); set nested; _save(); if notify and callback: callback(path, old, new)
_save: if corrupt and path exists → os.replace(path, path + ".bak"); corrupt = False
       tmp = path.with_name(f"{name}.{uuid}.tmp"); tmp.write_text(json.dumps(data, indent=2))
       try os.replace(tmp, path) except PermissionError: retry once; second failure → log warning, unlink tmp, keep memory
```

## DATA

- `Settings.get("repos.x.show")` → `True` without a saved value; `get("filters.show_bot")` → `True`.
- `catalogue_from_config` keeps only `workflow_labels` entries; `default_status` = the one with `default: true`.
- `RepoRegistry.canonical_key("OWNER/Repo", 5)` → `("owner/repo", 5)` when the registry spells it `owner/repo`; unknown repo → `None`.

## Tests (write first; paths relative to `tests/hub/core/`)

- `test_settings.py`: defaults (incl. `repos.*` wildcard); saved values win; unknown top-level keys survive a save; `update` calls the callback with `(path, old, new)` and not with `notify=False`; `Settings` snapshot unaffected by a later `update`; corrupt file → defaults, file untouched until the first `update`, then `hub.json.bak` holds the old bytes; `PermissionError` on `os.replace` twice → warning logged, in-memory value kept, no exception (monkeypatch `os.replace`); one `PermissionError` then success → saved.
- `test_model.py`: `RowFacts.get` returns the fact / `None`; `CellMap.get`; `LinkIndex()` has all six fields empty; `empty_snapshot` has no rows.
- `test_labels.py`: `catalogue_from_config` on a fixture dict (incl. a `status-01b` entry and a default); `short`; `load_label_catalogue()` loads the bundled file and has a default status.
- `test_repos.py`: `by_name`, `by_full_name` casefolded, `canonical_key`.
- `test_links.py`: no builders → empty `LinkIndex`; two fake builders chained in order; a builder receives the catalogue and the registry.
