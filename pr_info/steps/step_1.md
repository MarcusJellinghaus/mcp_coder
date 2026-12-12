# Step 1 — Split `HubEngine` into `EnginePublish` → `EngineCommands` → `HubEngine`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), plus
> `.claude/knowledge_base/refactoring_principles.md`. Implement step 1 only: move the
> listed methods and constants out of `src/mcp_coder/hub/core/engine.py` into two new base
> classes **by hand** (whole methods, unchanged bodies; `move_symbol` cannot move methods),
> make `HubEngine` inherit from `EngineCommands`, and change the one logger string in
> `tests/hub/core/test_engine_sources.py`. Make no other edits. Run the project's checks,
> then make exactly one commit.

## Precondition

Re-read `engine.py`. If it is no longer 720 lines, or the sections below have moved or changed
so that the move lists no longer fit, write one line to `pr_info/.blocked.txt` and stop.

## TDD note

This is a pure move: the existing tests are the safety net. Make the test edit first. It
passes before and after the move, because `caplog` captures through the root logger. It
must still name the logger that really emits the record.

- **WHERE:** `tests/hub/core/test_engine_sources.py`, in
  `test_raising_contributor_keeps_snapshot_and_resets_the_source` (~line 499).
- **WHAT:** `logger="mcp_coder.hub.core.engine"` → `logger="mcp_coder.hub.core.engine_publish"`.
- Leave the string in `test_registry_error_in_loop_thread_keeps_the_loop_alive` (~line 522)
  unchanged: `start` / `_loop` stay in `engine.py`.

## WHERE

- create `src/mcp_coder/hub/core/engine_publish.py`
- create `src/mcp_coder/hub/core/engine_commands.py`
- modify `src/mcp_coder/hub/core/engine.py`

## WHAT

### `engine_publish.py` (~205 lines)

The module-level code below is new; the moved statements are unchanged.

```python
"""<module docstring: rate-limit pause and snapshot publishing of the hub engine>"""

from __future__ import annotations
# imports needed by the moved code (relative, like engine.py); never `from .engine ...`

__all__ = ["EnginePublish"]

logger = logging.getLogger(__name__)

RATE_LIMIT_PAUSE = timedelta(minutes=5)          # moved, with its docstring
_UNSET = object()                                # moved, with its docstring


class EnginePublish:
    """<docstring: rate-limit pause and publish of HubEngine; HubEngine.__init__ sets
    the attributes annotated here>"""

    _options: HubOptions
    _registries: Registries
    _store: SettingsStore
    _on_snapshot: Callable[[HubSnapshot], None]
    _clock: Callable[[], datetime]
    _cycles: list[Cycle]
    _state: EngineState
    _sched_lock: threading.Lock
    _intervals: dict[str, timedelta | None]
    _paused_until: datetime | None
    _active_keys: frozenset[IssueKey]
    _registry: tuple[RepoRegistry, str | None]
    _snapshot: HubSnapshot
    _last_full: FullBuild | None
    _signatures: dict[str, object]
    _cycle_runner: CycleRunner

    def _active_pause(self, now: datetime) -> datetime | None: ...      # moved
    def _pause(self, exc: GitHubRateLimitError) -> None: ...            # moved
    # --- publish  (section comment moves along, or is dropped)
    def _publish(self, footer_only: bool = False) -> None: ...          # moved
    def _prune_local_favourites(self, snapshot: HubSnapshot, registry: RepoRegistry) -> None: ...  # moved
    def _request_changed(self, snapshot: HubSnapshot, inputs: PublishInputs) -> None: ...          # moved
```

Moved from `engine.py`:
- lines 91–95: `RATE_LIMIT_PAUSE`, `_UNSET`, each with its docstring;
- lines 383–402: `_active_pause`, `_pause`;
- lines 608–720: the `# --- publish` comment, `_publish`, `_prune_local_favourites`, `_request_changed`.

Expected imports (ruff decides the final set): `logging`, `threading`, `Callable`,
`datetime`, `timedelta`, `GitHubRateLimitError`, `log_rate_limit_stop`,
`Cycle`, `TriggeredCycle`, `cycle_repos` (`.cycles.base`), `as_utc` (`.engine_actions`),
`CycleRunner` (`.engine_cycles`), `LOCAL_FAVOURITES_KEY`, `clean_local_favourites`
(`.favourite_entries`), `log_launch_changes` (`.launch_notices`), `HubSnapshot`, `IssueKey`
(`.model`), `HubOptions` (`.options`), `FullBuild`, `PublishInputs`, `Registries`,
`build_snapshot`, `footer_snapshot`, `full_build`, `reuse_previous`, `rows_reusable`
(`.publish`), `RepoRegistry` (`.repos`), `prune_local_favourites` (`.rows.favourites`),
`SettingsStore` (`.settings`), `open_pr_numbers` (`.sources.pr_health`), `EngineState`
(`.state`).

Take each import line from `engine.py`'s current imports (same module path, relative style),
not from this list.

### `engine_commands.py` (~125 lines, no logger)

```python
"""<module docstring: action and settings commands of the hub engine>"""

from __future__ import annotations
# imports needed by the moved code; never `from .engine ...`

__all__ = ["EngineCommands"]


class EngineCommands(EnginePublish):
    """<docstring: actions and settings setters of HubEngine; HubEngine.__init__ sets
    the attributes annotated here>"""

    _action_runner: ActionRunner
    _columns: tuple[ColumnSpec, ...]
    _publish_workers: DaemonWorkers

    # --- actions  (moved)
    def run_action(self, action_id: str, key: IssueKey | None = None,
                   repo: RepoName | None = None) -> Future[ActionResult]: ...   # moved
    def _merge_action(self, result: ActionResult) -> None: ...                  # moved
    # --- settings  (copy of the comment)
    def set_filters(self, filters: Filters) -> Future[None]: ...                # moved
    def set_column_filters(self, mapping: Mapping[str, Sequence[str]]) -> Future[None]: ...  # moved
    def set_view_mode(self, mode_id: str) -> Future[None]: ...                  # moved
    def set_local_favourite(self, key: IssueKey, on: bool) -> Future[None]: ... # moved
```

Moved from `engine.py`: lines 492–524 (the `# --- actions` comment, `run_action`,
`_merge_action`) and lines 527–577 (the four `set_*` methods).

Expected imports: `Mapping`, `Sequence`, `Future`, `ActionContext` (`.actions.base`),
`ColumnSpec` (`.columns.base`), `ActionRunner` (`.engine_actions`), `EnginePublish`
(`.engine_publish`), `LOCAL_FAVOURITES_KEY` (`.favourite_entries`), `COLUMN_FILTERS_KEY`,
`Filters`, `filterable_columns`, `merge_column_filters` (`.filters`), `IssueKey`, `RepoName`
(`.model`), `ActionResult` (`.results`), `toggle_local_favourite` (`.rows.favourites`),
`DaemonWorkers` (`.workers`).

Take each import line from `engine.py`'s current imports (same module path, relative style),
not from this list.

### `engine.py` (~470 lines)

- `class HubEngine:` → `class HubEngine(EngineCommands):`. Keep
  `# pylint: disable=too-many-instance-attributes` and the docstring.
- Delete the moved constants and methods. Keep the `# --- settings` comment, now directly
  above `_shown_repos`.
- `__init__`, properties, `start` / `_loop` / `stop`, `tick`, `_migrate_launch_defaults`,
  `refresh`, `_make_cycle_ctx`, `_cycle_done`, `_finish_cycle`, `_shown_repos` and
  `_on_settings_change` stay unchanged.
- Add `from .engine_commands import EngineCommands`. Remove only the imports that are now
  unused. Expected: `GitHubRateLimitError`, `log_rate_limit_stop`, `as_utc`, `ActionContext`,
  `TriggeredCycle`, `.favourite_entries`, `.filters`, `log_launch_changes`, the `.publish`
  names except `FullBuild` / `Registries`, `.rows.favourites`, `open_pr_numbers` and `ActionResult`.
- `__all__` and the module docstring are unchanged.

## HOW

- Order inside each new file follows the original order in `engine.py`, so the compact
  diff reads as moves.
- Bare annotations create no class attribute; `HubEngine.__init__` still assigns every field.
- `SourceRunner(publish=self._publish, active_pause=self._active_pause, pause=self._pause)`
  and `ActionRunner(merge=self._merge_action, publish=self._publish)` in `__init__` bind
  inherited methods; nothing changes there.
- No stub methods on either base.

## ALGORITHM

```
cut RATE_LIMIT_PAUSE, _UNSET, _active_pause, _pause, publish section  -> EnginePublish
cut actions section + four set_* setters                              -> EngineCommands(EnginePublish)
HubEngine base := EngineCommands
add annotations + docstrings + __all__ (+ logger in engine_publish only)
fix imports in all three modules (ruff F401 / mypy decide)
```

## DATA

There are no new values or return types. `RATE_LIMIT_PAUSE` is still `timedelta(minutes=5)`,
and `_UNSET` is still the sentinel `object()`.

## Failure rule

If mypy rejects the base-class annotations together with the annotated assignments in
`HubEngine.__init__`, and the only fix would be an edit outside the allowed list, write one
line to `pr_info/.blocked.txt` and stop.

## Done when

- The project's checks pass for the changed modules (`tests/hub/core/test_engine*.py`).
- The project's checks pass, including the full unit suite and the `hub_ui_integration` tests
  (both required by the issue; UI callers reach the moved methods through the
  `HubEngineLike` / `ToggleTarget` protocols).
- A pylint run with `R0401` (cyclic-import) reports nothing for `engine_publish.py` or
  `engine_commands.py`.
- The compact diff of the source change shows only moved code, imports and the allowed edits.
- `engine.py`, `engine_publish.py` and `engine_commands.py` are each well below 650 lines.
- There is exactly one commit, e.g. `refactor(hub): split HubEngine into EnginePublish and EngineCommands bases (#1779)`.
