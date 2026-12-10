# Summary — #1723 fix(hub): `hub.json` can end up as zero bytes after a crash; a reset to defaults is silent

## Problem

A PC crash left `hub.json` and `hub.json.bak` all `0x00`. The next hub start
ran on `DEFAULTS` (Launch bot / interactive off, filters, repos, layout lost)
with no trace: `SettingsStore._load` logged its WARNING before `HubEngine.start()`
attached the hub's log handlers, and nothing in the UI said so.

Causes:

- `_write_file` writes a temp file and `os.replace`s it, but never `fsync`s it.
  NTFS keeps the new size with zero-filled data when the machine stops first.
- `.bak` is only written by the corrupt-file path (the corrupt file is moved
  there), so it never holds a good copy.
- `_load` never tries `.bak`; the reset notice is invisible.

## Design changes

All write / load logic stays in the leaf module `hub/core/settings.py`.

| Area | Before | After |
|---|---|---|
| Write | temp file + `os.replace` | `_write_durable`: temp file + `flush` + `os.fsync` + `os.replace`, one `PermissionError` retry on replace. Used for `hub.json` **and** `hub.json.bak`. |
| Backup | `_corrupt` flag; corrupt `hub.json` **moved** to `.bak` on the first save | Before every write `_write_file` reads `hub.json`: a JSON object → written to `.bak` (durable); unreadable → **copied** to `hub.json.corrupt-<YYYYmmdd-HHMMSS>`; missing → nothing. Then the new content is written. `_corrupt` flag and `backup_corrupt` parameter removed. |
| Readability | ad-hoc in `_load` | One helper `_read_object(path)`: retries once on `PermissionError`, requires a JSON object. Used by `_load` (for `hub.json` and `.bak`) and by `_write_file`. Zero-byte / all-NUL files fail `json.loads` → unreadable. |
| Load | unreadable → `{}` + WARNING | `hub.json` missing → `{}` (fresh install, no notice). Unreadable → try `.bak`: good → use it, record `restored`; else `{}`, record `defaults`. `_load`'s own line is DEBUG. |
| Load-problem record | none | `SettingsLoadProblem(kind, file, error, backup_time)` in `settings.py`, exposed as `SettingsStore.load_problem`; `text()` / `details()` hold the wording for both footer and log. Shared with #1722 (it extends this record). |
| Logging the notice | lost (before handlers) | `SettingsStore.log_load_problem()` logs one WARNING on the settings module logger (`mcp_coder.hub.core.settings`); `HubEngine.start()` calls it right after attaching the hub's handlers → reaches `hub.log` and the log view. #1722 routes this logger into `hub-launch.log`. |
| UI | nothing | `PublishInputs.settings_problem` → `HubSnapshot.settings_problem` (default `None`, filled in `publish._envelope`, so full and footer-only publishes carry it) → new footer segment `settings_notice` (left zone, order 25, yellow, tooltip = details) shown until the next restart. No UI (`hub/ui`) code change: `ui/footer.py` renders any `FooterItem` by id. |

Notice wording (`SettingsLoadProblem.text()`):

- restored: `Hub settings were unreadable — restored from backup of <YYYY-MM-DD HH:MM>`
- defaults: `Hub settings were unreadable — defaults loaded; Launch bot and Launch interactive are off`

Decisions taken:

- `hub.json` missing (even with a `.bak` present) means fresh install → defaults, no notice.
- After a restore from `.bak`, `hub.json` is rewritten on the next save (the
  pre-write step then copies the corrupt file to `.corrupt-<ts>` and leaves the good `.bak` alone).
- No directory fsync (impossible on Windows; NTFS journals the rename).
- `.corrupt-<ts>` files are not pruned.
- Text mode kept for writes (same bytes as today, CRLF on Windows).

## Files

Modified:

- `src/mcp_coder/hub/core/settings.py` — durable write, backup on write, `_read_object`, recovery, `SettingsLoadProblem`, `load_problem`, `log_load_problem`
- `src/mcp_coder/hub/core/engine.py` — `start()` calls `log_load_problem()`; `_publish` passes `settings_problem`
- `src/mcp_coder/hub/core/model.py` — `HubSnapshot.settings_problem`
- `src/mcp_coder/hub/core/publish.py` — `PublishInputs.settings_problem`, `_envelope`
- `src/mcp_coder/hub/core/footer/basic.py` — `render_settings_notice`, `SETTINGS_NOTICE`
- `src/mcp_coder/hub/core/footer/__init__.py` — register `SETTINGS_NOTICE`
- `tests/hub/core/test_settings.py` — rewritten corrupt tests, new write / load cases
- `tests/hub/core/test_settings_writer.py` — fakes use `_write_file(path, text)`; corrupt-file writer test rewritten
- `tests/hub/core/test_engine_log_handlers.py` — notice logged after start
- `tests/hub/core/footer/test_basic.py` — renderer tests, segment lists
- `tests/hub/core/test_publish_footer_only.py` — `settings_problem` reaches the snapshot and footer
- `docs/hub/data-model.md` — §4.11 field + footer segment list, §4.12 recovery, §5.1 `hub.json` writer row

Created: none (besides these plan files).

## Steps

1. Durable write + backup on every write (`settings.py`, write side).
2. Recovery from `.bak` + load-problem record (`settings.py`, load side).
3. Engine logs the notice after `start()`.
4. Snapshot field + `settings_notice` footer segment + docs.

## Out of scope

Other writers without `fsync` (`jenkins_operations/log_cache.py`, mcp-workspace
cache store, vscodeclaude `sessions.py`, `helpers.py`, `audit.py`,
`status_file.py`, `workspace.py`).

Conditional on #1722: routing the notice into `hub-launch.log` is done here
(step 3) only if #1722 has merged first; otherwise #1722 wires it.
