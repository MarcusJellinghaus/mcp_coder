# Step 3 — Engine Protocols and `FakeEngine` extension

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary. Produce exactly one commit.

## WHERE

- Modify `src/mcp_coder/hub/core/ui_registry.py`
- Create `src/mcp_coder/hub/ui/base.py` (Qt-free)
- Modify `tests/hub/conftest.py` (`FakeEngine`, `fixture_fake_engine`)
- Modify `tests/hub/test_fixtures.py` (`FakeEngine(...)` calls get `settings_path`)
- Create `tests/hub/ui/test_engine_protocol.py` (Qt-free, not marked)

## WHAT

```python
# hub/core/ui_registry.py
class ToggleTarget(Protocol):
    @property
    def settings(self) -> SettingsStore: ...
    def set_filters(self, filters: Filters) -> Future[None]: ...

def apply_toggle(target: ToggleTarget, toggle: ToolbarToggle, value: bool) -> Future[None] | None: ...

# hub/ui/base.py
class HubEngineLike(ToggleTarget, Protocol):
    @property
    def columns(self) -> Sequence[ColumnSpec]: ...
    @property
    def log_handlers(self) -> Mapping[str, logging.Handler]: ...
    def run_action(self, action_id: str, key: IssueKey | None = None,
                   repo: RepoName | None = None) -> Future[ActionResult]: ...
    def set_view_mode(self, mode_id: str) -> Future[None]: ...
    def stop(self) -> None: ...

def locked_by_no_launch(key: str) -> bool: ...
```

`FakeEngine` (tests/hub/conftest.py):

```python
def __init__(self, snapshots=(), runner=None, *, settings_path: Path,
             columns: Sequence[ColumnSpec] | None = None) -> None
# attributes: settings: SettingsStore, columns: tuple[ColumnSpec, ...] (default
# tuple(mcp_coder.hub.core.columns.COLUMNS)), log_handlers: dict = {},
# started: bool, stopped: bool, view_modes_set: list[str], filters_set: list[Filters]
def set_filters(self, filters: Filters) -> Future[None]
def set_view_mode(self, mode_id: str) -> Future[None]
def start(self) -> None
def stop(self) -> None
```

## HOW

- `ui_registry.py`: drop the `TYPE_CHECKING` import of `HubEngine`; import
  `SettingsStore` from `.settings` and `Future` as today. `apply_toggle` body unchanged
  (it already only uses `settings` and `set_filters`).
- `hub/ui/base.py` imports only `hub.core` modules and stdlib — no PySide6 (it is
  imported by Qt-free tests and by `repo_dialog` / `main_window` later).
- `locked_by_no_launch` is the one rule for `--no-launch`: used by the toolbar (step 11)
  and the repo dialog (step 13).
- `FakeEngine.set_filters` / `set_view_mode` write through the store like the real
  engine (`update("filters", lambda _o: filters.to_dict(), notify=False)`,
  `update("view_mode", lambda _o: mode_id, notify=False)`), record the call and return
  a resolved future. `settings_path` is required so a fake never touches the user's
  `hub.json`; `fixture_fake_engine` takes `tmp_path`.
- Keep `tests/hub/conftest.py` under 750 lines (it is ~670). If it would cross 750,
  move `FakeActionRunner` and `FakeEngine` to `tests/hub/fakes.py` with
  `mcp__mcp-tools-py__move_symbol` and update imports.

## ALGORITHM

```
locked_by_no_launch(key):
    parts = key.split(".")
    if parts[0] == "launch": return True
    return parts[0] == "repos" and len(parts) == 3 and parts[2] in ("interactive", "bot")
```

## DATA

- `ToggleTarget`, `HubEngineLike`: structural types; `HubEngine` and `FakeEngine` both
  satisfy `HubEngineLike` without inheriting.

## Tests (write first)

`tests/hub/ui/test_engine_protocol.py`:
- `def _accepts(engine: HubEngineLike) -> HubEngineLike: return engine`; call it with
  `FakeEngine(settings_path=tmp_path / "hub.json")` and with `engine_factory()` (real
  `HubEngine`) — mypy checks the conformance, the test asserts identity.
- `locked_by_no_launch`: `launch.interactive`, `launch.bot`, `repos.x.interactive`,
  `repos.x.bot` → True; `repos.x.show`, `filters.show_bot`, `probe.enabled` → False.

`tests/hub/test_fixtures.py`:
- Update the two `FakeEngine(...)` calls; add: `set_filters` / `set_view_mode` write
  the store and resolve; `stop()` sets `stopped`.

`tests/hub/core/test_ui_registry.py`: unchanged and passing (also add one test calling
`apply_toggle` with a `FakeEngine`, checking `filters_set`).
