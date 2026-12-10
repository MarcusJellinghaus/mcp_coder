# Summary — #1722 fix(hub): Launch bot — on means on, and say clearly when it doesn't dispatch

Part of epic #1719. Related: #1723 (not merged yet — this issue wires the settings-reset notice into the launch log).

## Goal

With the Launch bot (or Launch interactive) toolbar toggle on, the hub either
works or says why it does not — in the footer and in a launch log that survives
DEBUG-level `hub.log` rotation.

## Design decisions (simplified plan, KISS)

| Topic | Decision |
|---|---|
| Master switches | Per-repo `repos.*.bot` / `repos.*.interactive` default **on**; the global `launch.*` toggles stay off by default. |
| Migration | `hub.json` gets top-level `"settings_version": 2`. An existing file without the marker gets explicit `false` for `bot` / `interactive` of every configured repo without a value, plus the marker, in one save. Missing or corrupt file → marker set in memory at load. Runs in `HubEngine.start()` **before the first `tick()`** (a tick starts cycles), after the log handlers are attached; skipped while the registry has a `config_error`. |
| Bot repo set (one rule) | `cycle_repos("bot", …)` additionally drops a repo without `executor_job_path` unless `repos.<name>.bot` is saved explicitly as `true`. Every caller (engine, snapshot, tooltip, row why-line) uses this one rule. A repo with an executor section that fails `validate_repo_config` stays in the bot set (and in the tooltip) under default settings. `bot_config_problem(repo)` (in `cycles/launch_bot.py`) tells the two config problems apart: `no_job_path` (no `executor_job_path`) vs. an invalid executor section. In the cycle, every repo of `ctx.repos` that fails `validate_repo_config` counts as "skipped (config)" with one WARNING per (repo, error). After `cycle_repos` that is an invalid executor section not saved `false`, or a missing `executor_job_path` with `bot: true` saved. |
| "No repo enabled" | `HubSnapshot.launch_repos: Mapping[str, tuple[RepoName, ...]]` — a key (`"bot"`, `"interactive"`) only when the global toggle is on, `--no-launch` is not set and there is no `config_error` (an unreadable `config.toml` stays the visible cause, no "no repo enabled" footer or WARNING). Empty tuple = no repo enabled. Computed in `publish._envelope` (full and footer-only publishes). |
| One change line | The publish worker logs one line when a toggle's repo set changes: WARNING `… no repo enabled …` when empty, else INFO listing the repos plus the repos left out for missing executor config. |
| Bot outcome line | One change-only line per bot outcome (`started N`, `0 started`, `lock held by …`, `no usable repo`, `failed: …`) replaces `_log_skip_line` / `_log_error`. |
| Warnings | One `BotSummary.warning: str \| None` (yellow footer, tooltip) set by one `_with_warning` step after every run (carry-over runs included). Two rules: lock held ≥ 5 min with bot work pending; pickup issues waiting > 10 min with executors idle and the last run starting 0 builds. WARNING when a warning kind appears, INFO when it clears. |
| Launch log | `~/.mcp_coder/logs/hub-launch.log`, `RotatingFileHandler` 1 MB × 3, fixed INFO, accepts only `mcp_coder.hub.bot` and `mcp_coder.hub.launch` records. `set_log_level` only adjusts `hub_file` / `log_buffer`; every other handler counts towards the root minimum. |
| Cycle errors | `_finish_cycle` logs a failed run on the cycle's own logger (`log_name` attribute), so it reaches the launch log. |
| Notices | `SettingsStore.load_problem` (set when `hub.json` was unreadable) and the migrated repo names are logged by the engine on `mcp_coder.hub.launch` after the handlers are attached. |
| "see hub.log" texts | Bot footer "no usable repo" tooltip → `hub-launch.log` (the `bot skips …` line lives there). `NOT_STARTED_REASON` and the footer's "Failed: …" tooltip stay on `hub.log`: their detail is logged by vscodeclaude / coordinator loggers, which do not go to the launch log. |
| Bot checkbox (Settings → Repos…) | `RepoSetting.disabled` takes `(repo, settings)`. Only a repo with **no `executor_job_path`** and no saved `bot: true` shows the Bot checkbox **unticked and disabled**, with the reason as tooltip. The bot never runs for it and it never counts as skipped. Every other repo shows its `repos.<name>.bot` value (default on), **enabled**. That includes a repo with an **invalid executor section** (ticked by default, counted as "skipped (config)" with the reason in the footer tooltip) and a no-job-path repo with `bot: true` saved. Unticking saves `false` and takes the repo out of the bot set and the count, so Settings → Repos… stays the way to exclude a repo. |
| Not changed | Dispatch logic (`run_dispatch_cycle`) and the scheduled coordinator job (#1588) are out of scope. |

## Architectural changes

- **Settings (`hub/core/settings.py`)**: new defaults, `SETTINGS_VERSION_KEY` / `SETTINGS_VERSION`, `SettingsStore.load_problem`, `SettingsStore.migrate_launch_defaults(names)`, `Settings.saved(path)` (saved value without defaults).
- **New module `hub/core/launch_notices.py`**: keeps `engine.py` small. `apply_settings_notices(store, registry, config_error)` (migration + notices at start) and `log_launch_changes(old, new, registry, settings)` (the change line).
- **Cycle scope (`hub/core/cycles/base.py`)**: bot rule in `cycle_repos`; new `launch_repo_sets(...)` and `no_executor_repos(...)`.
- **Snapshot (`hub/core/model.py`, `publish.py`)**: new `HubSnapshot.launch_repos` field.
- **Bot cycle (`hub/core/cycles/launch_bot.py`)**: `BotSummary` gains `skipped`, `pid`, `since`, `warning`; one outcome line; lock-since tracking; warning rules.
- **Logging (`log_handlers.py`, `log_buffer.py`, `engine.py`)**: third handler `launch_file`; level rule fix; cycle failures on the cycle logger.
- **Footer**: `footer/launch_bot.py` and `footer/sessions.py` render "no repo enabled"; bot footer shows skipped repos, lock pid / since, warning.
- **UI (`hub/ui/window_chrome.py`, `main_window.py`)**: Launch toggle tooltips list the repo set from each snapshot.
- **Shared helper (`jenkins_operations/label_mismatch.py`)**: `executors_idle(summary)`.

## Files created or modified

Created:
- `src/mcp_coder/hub/core/launch_notices.py`
- `tests/hub/core/test_launch_notices.py`
- `pr_info/steps/summary.md`, `pr_info/steps/step_1.md` … `step_7.md`

Modified (source):
- `src/mcp_coder/hub/core/settings.py`
- `src/mcp_coder/hub/core/settings_ui.py` (docstrings; `RepoSetting.disabled(repo, settings)`; Bot checkbox value / disabled rule)
- `src/mcp_coder/hub/ui/repo_dialog.py` (`_disabled_reason` passes the settings)
- `src/mcp_coder/hub/ui/log_view.py` (imports `LAUNCH_LOGGERS`)
- `src/mcp_coder/hub/core/engine.py`
- `src/mcp_coder/hub/core/cycles/base.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` (`log_name`)
- `src/mcp_coder/hub/core/log_handlers.py`
- `src/mcp_coder/hub/core/log_buffer.py`
- `src/mcp_coder/hub/core/model.py`
- `src/mcp_coder/hub/core/publish.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`
- `src/mcp_coder/hub/core/footer/sessions.py`
- `src/mcp_coder/hub/ui/window_chrome.py`
- `src/mcp_coder/hub/ui/main_window.py`
- `src/mcp_coder/jenkins_operations/label_mismatch.py`

Modified (tests):
- `tests/hub/conftest.py` (`EngineFactory` writes the marker; launch-log path redirect)
- `tests/hub/core/test_settings.py`, `tests/hub/core/cycles/test_base.py`, `tests/hub/core/test_engine_cycles.py`, `tests/hub/core/test_engine_log_handlers.py`, `tests/hub/core/test_log_buffer.py`, `tests/hub/core/test_log_file.py`, `tests/hub/core/test_publish.py`, `tests/hub/core/footer/test_launch_bot.py`, `tests/hub/core/footer/test_sessions.py`, `tests/hub/core/cycles/test_launch_bot.py`, `tests/hub/ui/test_window_chrome.py`, `tests/jenkins_operations/test_label_mismatch.py`, `tests/hub/core/test_launch_notices.py` (new), `tests/hub/core/test_settings_ui.py`, `tests/hub/core/test_settings_ui_repo_extras.py`, `tests/hub/ui/test_repo_dialog.py`, `tests/hub/ui/test_log_view.py`, `tests/hub/ui/test_app.py`, `tests/hub/ui/test_tray.py`, plus any test that relied on per-repo default off.

Modified (docs):
- `docs/hub/data-model.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/repo.md`, `docs/hub/open-decisions.md` (D-28), `docs/hub/requirements.md` (R-60), `docs/hub/architecture.md`

## Steps

1. Settings migration, load notice, engine start order (`launch_notices.apply_settings_notices`).
2. New per-repo defaults (on), the bot rule in `cycle_repos`, the Bot checkbox rule in Settings → Repos….
3. `hub-launch.log` handler, `set_log_level` fix, cycle failures on the cycle logger.
4. `HubSnapshot.launch_repos`, the change line, "no repo enabled" footers.
5. Toolbar tooltips list the repo sets.
6. Bot cycle: one outcome line, skipped repos, lock pid / since.
7. Bot cycle warnings: lock held ≥ 5 min, waiting work > 10 min.

## Checks (every step)

Per `.claude/CLAUDE.md`: `run_format_code`, `run_mypy_check`, `run_ruff_check`, `run_pytest_check` with the unit-marker filter on the changed modules' tests; full unit suite once before the step's commit. Run `run_lint_imports_check` / `run_tach_check` when a step adds an import between hub modules.
