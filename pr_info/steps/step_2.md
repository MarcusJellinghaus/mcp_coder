# Step 2 — Recover from `hub.json.bak` and keep a load-problem record

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_2.md`) for issue #1723. Step 1 is done
> (`_read_object`, `_write_durable`, `_write_file(path, text)` exist in
> `src/mcp_coder/hub/core/settings.py`). TDD: write the tests first, then change
> `SettingsStore._load` and add `SettingsLoadProblem`. Run the quality checks,
> then format and commit once.

## Precondition

If `src/mcp_coder/hub/core/settings.py` has no `_read_object` function, write one
line to `pr_info/.blocked.txt` and stop.

If `settings.py` already defines a load-problem record (added by #1722), extend
that record with the fields below instead of adding a second class.

## If #1722 merged first

If `settings.py` already has #1722's migration marker (`settings_version`):

- The migration rule "file exists and has no marker" counts only data loaded
  from `hub.json` or from `.bak` (a restore runs the migration on the `.bak`
  data, as for a readable `hub.json`).
- A reset to defaults (record kind `defaults`) sets `settings_version` in
  memory at load, as for a fresh install, so no migration runs.
- Extra tests in `tests/hub/core/test_settings.py`:
  - `test_reset_to_defaults_sets_migration_marker`: all-NUL `hub.json`, no
    `.bak` → the store holds `settings_version`; the first save writes it.
  - `test_restore_from_backup_applies_migration_rule`: corrupt `hub.json` +
    `.bak` without the marker → the migration rule applies to the `.bak` data
    (treated as an existing file without the marker); `.bak` with the marker →
    no migration.

If the marker does not exist, skip this section.

## WHERE

- `src/mcp_coder/hub/core/settings.py`
- `tests/hub/core/test_settings.py`
- `docs/hub/data-model.md` (§4.12, one paragraph)

## WHAT

```python
@dataclass(frozen=True)
class SettingsLoadProblem:
    """Why the settings did not come from a readable ``hub.json``."""

    kind: Literal["restored", "defaults"]
    file: Path                      # the unreadable hub.json
    error: str                      # hub.json error; for "defaults" also the .bak state
    backup_time: datetime | None    # .bak mtime (local, aware) when restored

    def text(self) -> str: ...      # one-line footer / log text
    def details(self) -> str: ...   # tooltip: file names and error, multi-line

class SettingsStore:
    @property
    def load_problem(self) -> SettingsLoadProblem | None: ...
    def log_load_problem(self) -> None: ...   # one WARNING on this module's logger; no-op without a problem
```

## HOW

- New imports: `datetime` (`from datetime import datetime`), `Literal`.
- `self._load_problem: SettingsLoadProblem | None = None` set in `__init__`
  **before** `self._data = self._load()`.
- `_load` logs only at DEBUG; the WARNING is emitted by `log_load_problem`,
  which the engine calls after its handlers are attached (step 3).
- `log_load_problem` uses the module `logger` (`mcp_coder.hub.core.settings`):
  `logger.warning("%s\n%s", problem.text(), problem.details())`.
- Nothing is written at load; after a restore, the next save rewrites
  `hub.json` (step 1's pre-write step copies the corrupt file to
  `.corrupt-<ts>` and leaves the good `.bak` alone).

## ALGORITHM

```text
_load():
    data, error = _read_object(path)
    if data is not None: return data
    if error is None: return {}                      # missing → fresh install, no record
    bak = path + ".bak"; bak_data, bak_error = _read_object(bak)
    if bak_data is not None: record("restored", path, error, mtime(bak)); return bak_data
    record("defaults", path, f"{error}; backup {bak.name}: {bak_error or 'missing'}", None); return {}
```

## DATA

- `text()`:
  - restored: `Hub settings were unreadable — restored from backup of {backup_time:%Y-%m-%d %H:%M}`
  - defaults: `Hub settings were unreadable — defaults loaded; Launch bot and Launch interactive are off`
- `details()` (lines joined by `\n`):
  - `Unreadable: {file} ({error})`
  - restored: `Loaded from {file.name}.bak, saved {backup_time:%Y-%m-%d %H:%M}`
  - both: `The unreadable file is kept as {file.name}.corrupt-<time> on the next save.`
- `backup_time` = `datetime.fromtimestamp(bak.stat().st_mtime).astimezone()`.

## Tests (write first, `tests/hub/core/test_settings.py`)

- `test_missing_file_has_no_load_problem`: no file (also with a valid `.bak`
  present) → defaults, `load_problem is None`.
- Parametrised over unreadable `hub.json` contents (`b""`, `b"\x00" * 857`,
  `b"{not json"`, `b"[1, 2]"`) with a valid `.bak` (`{"launch": {"bot": true}}`):
  `store.get("launch.bot") is True`, `load_problem.kind == "restored"`,
  `backup_time` equals the `.bak` mtime, `text()` contains `restored from backup of`.
- Same contents with `.bak` missing / all-NUL → defaults, `kind == "defaults"`,
  `text()` ends with `Launch bot and Launch interactive are off`; `details()`
  names `hub.json` and the error.
- Update step 1's `test_corrupt_file_is_copied_and_good_backup_kept`: the
  store now holds the values restored from `.bak` (not defaults) before the
  `update`; the rest of its assertions stay.
- `test_restored_settings_are_saved_on_next_write`: corrupt `hub.json` + good
  `.bak` → `update(...)` → `hub.json` holds the `.bak` data plus the update, one
  `hub.json.corrupt-*` exists, `.bak` unchanged.
- `test_load_retries_once_on_permission_error`: `hub.json` valid, `Path.read_text`
  raises `PermissionError` once (delay patched to 0) → saved values, no record.
- `test_log_load_problem`: `caplog` at WARNING on `settings_module.__name__` →
  one record with `text()`; a store without a problem logs nothing. Loading
  itself logs no WARNING.

## Docs

`docs/hub/data-model.md` §4.12, after the intro line: unreadable `hub.json`
(not a JSON object, zero bytes, NUL bytes) → the settings are loaded from
`hub.json.bak` if readable, else defaults; either case shows the
`settings_notice` footer item until the next restart and logs one WARNING after
start. A missing `hub.json` means a fresh install.

## Quality checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit-marker filter and
  `extra_args=["tests/hub/core/test_settings.py", "tests/hub/core/test_settings_writer.py"]`
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then one commit:
  `fix(hub): restore hub settings from hub.json.bak and record the reset`
