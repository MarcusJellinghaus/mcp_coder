# Step 1 — Settings migration, load notice, engine start order

See `pr_info/steps/summary.md` (rows "Migration" and "Notices").

No default changes yet: this step only adds the migration marker, the
migration and the notices, so step 2 can flip the defaults safely.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement step 1 only, test first: add the `settings_version` marker, the
> load-problem record and `SettingsStore.migrate_launch_defaults` to
> `hub/core/settings.py`, create `hub/core/launch_notices.py` with
> `apply_settings_notices`, and call it from `HubEngine.start()` before the
> first `tick()`. Make `EngineFactory` in `tests/hub/conftest.py` write the
> marker. Run the checks from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/settings.py`
- `src/mcp_coder/hub/core/launch_notices.py` (new)
- `src/mcp_coder/hub/core/engine.py` (`start()`)
- `tests/hub/core/test_settings.py`
- `tests/hub/core/test_launch_notices.py` (new)
- `tests/hub/conftest.py` (`EngineFactory.__call__`)
- Tests affected by the marker seeded at load (every first save of a fresh or corrupt store now contains `"settings_version": 2`):
  - `tests/hub/core/test_settings.py` — exact-content assertions in `test_corrupt_file_falls_back_and_is_backed_up` (~line 106) and `test_replace_fails_once_then_saves` (~line 155)
  - `tests/hub/ui/test_app.py`, `tests/hub/ui/test_log_view.py`, `tests/hub/ui/test_tray.py` — build the app / window without `EngineFactory` and read the saved `hub.json`

## WHAT

`settings.py`:

```python
SETTINGS_VERSION_KEY = "settings_version"
SETTINGS_VERSION = 2

class SettingsStore:
    load_problem: str | None          # property; message of an unreadable hub.json, else None
    def migrate_launch_defaults(self, names: Iterable[str]) -> tuple[str, ...]: ...
```

- `_load`:
  - file missing → `{SETTINGS_VERSION_KEY: SETTINGS_VERSION}`, no migration;
  - unreadable / not an object → same dict, `self._load_problem = "<the warning text>"` (keep the existing WARNING);
  - readable without the marker → `self._needs_migration = True`.
- `migrate_launch_defaults(names)`: no-op `()` unless `_needs_migration`.
- Extract the "save or mark dirty" tail of `update` into `_persist_locked()` and reuse it.

`launch_notices.py` (new, imports `settings`, `repos`, `cycles.launch_log.LOGGER_NAME`):

```python
logger = logging.getLogger(LOGGER_NAME)  # "mcp_coder.hub.launch"

def apply_settings_notices(store: SettingsStore, registry: RepoRegistry, config_error: str | None) -> None:
    """Log the settings load problem; migrate the launch defaults unless config.toml is unreadable."""
```

`engine.py`, `start()` after the handlers and warn-once are attached, before `self.tick()`:

```python
self._registry = self._registry_provider()
apply_settings_notices(self._store, *self._registry)
```

## ALGORITHM

```
migrate_launch_defaults(names):
  with lock: if not needs_migration: return ()
    needs_migration = False; repos = data["repos"] if dict else new dict
    for name in names: entry = repos.setdefault(name, {}) (replace non-dict)
      add False for "bot"/"interactive" when missing; record name if anything added
    data["repos"] = repos; data[SETTINGS_VERSION_KEY] = SETTINGS_VERSION; _persist_locked()
  return tuple(changed)

apply_settings_notices(store, registry, config_error):
  if store.load_problem: logger.warning(store.load_problem)
  if config_error is None:
    names = [ref.name for ref in registry.refs] + list(registry.errors)
    migrated = store.migrate_launch_defaults(names)
    if migrated: logger.info("Launch defaults are now on per repo; kept off for: %s", ", ".join(migrated))
```

## DATA

- `hub.json` after migration: `{"settings_version": 2, "repos": {"a": {"bot": false, "interactive": false, ...}}, ...}`; explicit values (incl. `true`) untouched.
- `migrate_launch_defaults` returns the names that got at least one new `false`.

## Tests (write first)

`test_settings.py`:
- missing file → `store.get("settings_version") == 2`, `load_problem is None`, migration returns `()`.
- corrupt file (`b"\x00" * 10`) → marker in memory, `load_problem` mentions the path, migration `()`.
- file without marker → migration writes `false` for repos without a value, keeps an explicit `true`, sets the marker; a second call returns `()`; a new store on the same file does not migrate again.
- file with the marker → migration `()`.
- migration with a writer thread running is on disk after `flush()`.

`test_launch_notices.py`:
- `config_error` set → no migration (marker still missing), load problem still logged.
- migrated names logged once at INFO on `mcp_coder.hub.launch` (`caplog`).

`test_engine_*` (existing file of your choice, e.g. `test_engine_cycles.py`):
- engine with a `hub.json` lacking the marker → after `start()` the store holds the explicit `false` values before the first cycle context is built.

`tests/hub/conftest.py`: `EngineFactory` writes `{SETTINGS_VERSION_KEY: SETTINGS_VERSION, **settings}` so existing engine tests keep their settings unmigrated.

Existing tests broken or touched by the seeded marker:
- `test_settings.py` ~line 106 (`test_corrupt_file_falls_back_and_is_backed_up`) and ~line 155 (`test_replace_fails_once_then_saves`): change the expected dict from `{"view_mode": "all"}` to `{SETTINGS_VERSION_KEY: SETTINGS_VERSION, "view_mode": "all"}` (import the constants; the corrupt case also proves the marker reaches the first save after a reset).
- `tests/hub/ui/test_app.py` (`run_hub` tests ~lines 234 and 480, `FakeEngine`, fresh `tmp_path`): they assert key membership (`"window" in saved`), which still holds; add `assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION` to the first one as the fresh-install check (the fake engine never migrates, so no `repos` entries appear).
- `tests/hub/ui/test_log_view.py` (~lines 260, 294) and `tests/hub/ui/test_tray.py` (~line 199): they read single keys (`saved["log"]["level"]`, `saved["tray"]["close_to_tray"]`) from a fresh store via `FakeEngine`; no assertion changes needed — run them in this step to confirm the extra top-level key breaks nothing; if any compares the whole dict, add the marker to its expected value as above.
