# Summary — #1777: split `hub/core/cycles/launch_bot.py` (740 lines) and its tests

Part of epic #1629. Pure move: no behaviour change. Goal: every touched source and test
file well below 650 lines.

Rules: `.claude/knowledge_base/refactoring_principles.md`,
`docs/processes-prompts/refactoring-guide.md`, the `move_symbol` fix-up section of #1629,
and the extra allowed edits listed in #1777 (module-qualified references to moved names,
the stale docstring of `test_launch_bot.py`, stale file names in `vulture_whitelist.py`
comments).

## Architectural / design changes

`launch_bot.py` mixes four concerns. Three move into their own modules in the same
package `mcp_coder.hub.core.cycles`; the cycle class stays.

| Module | Concern | Contents |
|---|---|---|
| `bot_summary.py` (new, ~90) | The run's outcome as a global fact | `LOGGER_NAME`, `BotKind`, `BotSummary`, `BOT_SUMMARY`, `outcome_line` |
| `bot_config.py` (new, ~70) | Is a repo's executor config usable | `BotConfigProblem`, `bot_config_problem`, `bot_config_error` |
| `launch_bot_records.py` (new, ~125) | Dispatch records → log lines and replacement issues | `LabelPair`, `Promotion`, `_label_pair`, `_swap`, `_log_record`, `_fetched_at`, `_apply_records` |
| `launch_bot.py` (kept, ~520) | The cycle itself | `LaunchBotCycle`, `_now`, `_covered`, `bot_signature`, `bot_work_pending`, `_summary`, `_result`, `_carry_over`, `CYCLE_NAME`, `LOCK_*`, `WAITING_WARN_AFTER`, `BotSignature`, `WarningKind`, `DispatchFn`, `ClientFactory`, `logger` |

Import direction (no cycles; the three new modules never import `launch_bot`):

```
bot_summary          <- model
bot_config           <- utils.repo_config, model
launch_bot_records   <- bot_summary (LOGGER_NAME), base, model, config.label_config, coordinator
launch_bot           <- bot_summary, bot_config, launch_bot_records, base, model, ...
```

Outside the package:
- `footer/launch_bot.py` → `BOT_SUMMARY`, `BotSummary` from `bot_summary`; `CYCLE_NAME` from `launch_bot`.
- `launch_notices.py`, `log_handlers.py` → `LOGGER_NAME` from `bot_summary`.
- `settings_ui.py` → `bot_config_problem` from `bot_config`.

Design constraints kept:
- **Logger name.** `launch_bot_records` logs via `logging.getLogger(LOGGER_NAME)` on
  `mcp_coder.hub.bot`, not `__name__`: `LAUNCH_LOGGERS`, `hub-launch.log`, the log view's
  "Launches only" filter and the test helper `bot_messages` select by that name.
  `bot_summary` and `bot_config` have no logger (they log nothing).
- **Name-bound imports stay where tests patch them:** `launch_bot` keeps
  `from .bot_config import bot_config_problem`; `settings_ui` keeps
  `from .cycles.bot_config import bot_config_problem`.
- **`_summary` (source) stays in `launch_bot`** next to its only caller.
- **No re-exports.** Every importer of a moved name imports it from its new module
  (mypy strict has no implicit re-export).
- No tach / import-linter change: `mcp_coder.hub` is one tach module; no `cycles`-level contract.
- `cycles/__init__.py` is unchanged (it imports only `LaunchBotCycle`).

Move method: by hand, whole top-level statements, nothing changed inside them; order
`bot_summary` → `bot_config` → `launch_bot_records` (one step each).

## Test layout

| File | Contents |
|---|---|
| `tests/hub/core/cycles/test_bot_config.py` (new) | the 3 `bot_config` tests (5 collected), `_VALID_CONFIG` |
| `tests/hub/core/cycles/test_launch_bot_records.py` (new) | the 11 records tests (13 collected), `LabelsConfig`, `labels_config` fixture, helpers `_key`, `_issue`, `_dispatched`, `_parked`, `_issue_ctx`, `_run`, `_labels`, constants `EARLIER`, `LATER`, `S01B`, `S02`, `S03`, `S04`, `LABELS_PATH`, `LABELS_CONFIG` |
| `tests/hub/core/cycles/test_launch_bot.py` (kept) | dispatch call, repo filter, summary paths, engine, registration (21 collected) |
| `tests/hub/core/cycles/conftest.py` | gains `_summary` and `_failed` (plain functions, no fixture) from `test_launch_bot.py` |

## Patch-target traps (must hold after the move)

- `labels_config` fixture patches `get_labels_config_path` and `load_labels_config` on
  **both** `launch_bot` (`_track_pickup`) and `launch_bot_records` (`_apply_records`).
  Silent if missed: the bundled `labels.json` gives the same promotions; only
  `labels_config.loads == 1` catches it.
- The three waiting-rule patches of `launch_bot.load_labels_config` stay on `launch_bot`:
  `test_broken_labels_config_keeps_the_failed_summary_and_replacements` (moves to the
  records test file, patch unchanged) and two in `test_launch_bot_warning.py`.
- `config_errors` (cycles conftest) patches `load_repo_config` / `validate_repo_config` on
  `bot_config`, `get_dispatch_delay_seconds` on `launch_bot`.
- `bad_problem` (`test_launch_bot_outcome.py`) keeps patching `launch_bot.bot_config_problem`
  and `launch_bot.get_dispatch_delay_seconds`.
- `load_repo_config` / `validate_repo_config` patches in `tests/hub/ui/test_launch_bot_ui.py`,
  `test_repo_dialog.py`, `test_repo_extras_ui.py` move to `bot_config` (these tests are
  `hub_ui_integration` — not in the unit run).
- `_now` stays in `launch_bot` (the conftest `Clock` patches it there).

## Baseline test counts (`--collect-only -q -n 0`, no marker filter, 2026-12-12)

| Selection | Before | After |
|---|---|---|
| `tests/hub/core/cycles/test_launch_bot.py` | 39 | 21 + `test_bot_config.py` 5 + `test_launch_bot_records.py` 13 = 39 |
| `tests/hub/core/cycles/test_launch_bot_outcome.py` | 16 | 16 |
| `tests/hub/core/cycles/test_launch_bot_trigger.py` | 19 | 19 |
| `tests/hub/core/cycles/test_launch_bot_warning.py` | 10 | 10 |
| `tests/hub/core/footer/test_launch_bot.py` | 24 | 24 |
| `tests/hub/core/test_settings_ui.py` | 34 | 34 |
| `tests/hub/ui/test_repo_dialog.py` | 15 | 15 |
| `tests/hub/ui/test_launch_bot_ui.py` | 4 | 4 |
| `tests/hub/ui/test_repo_extras_ui.py` | 12 | 12 |
| `tests/hub/core/cycles` (directory) | 216 | 216 |
| `tests/hub/ui` (directory) | 461 | 461 |

## Files created / modified

Created:
- `src/mcp_coder/hub/core/cycles/bot_summary.py`
- `src/mcp_coder/hub/core/cycles/bot_config.py`
- `src/mcp_coder/hub/core/cycles/launch_bot_records.py`
- `tests/hub/core/cycles/test_bot_config.py`
- `tests/hub/core/cycles/test_launch_bot_records.py`

Modified (src):
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`
- `src/mcp_coder/hub/core/launch_notices.py`
- `src/mcp_coder/hub/core/log_handlers.py`
- `src/mcp_coder/hub/core/settings_ui.py`

Modified (tests and other):
- `tests/hub/core/cycles/conftest.py`
- `tests/hub/core/cycles/test_launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot_outcome.py`
- `tests/hub/core/cycles/test_launch_bot_trigger.py`
- `tests/hub/core/cycles/test_launch_bot_warning.py`
- `tests/hub/core/footer/test_launch_bot.py`
- `tests/hub/core/test_settings_ui.py`
- `tests/hub/ui/test_launch_bot_ui.py`
- `tests/hub/ui/test_repo_dialog.py`
- `tests/hub/ui/test_repo_extras_ui.py`
- `vulture_whitelist.py` (one comment line)

Unchanged on purpose: `cycles/__init__.py`, `tests/hub/conftest.py` (`launch_bot.LaunchBotCycle`),
`tests/hub/core/sources/test_build_refresh_started.py` (`launch_bot.CYCLE_NAME`),
`tach.toml`, `.importlinter`, `.large-files-allowlist`.

## Steps

1. `step_1.md` — move `bot_summary`.
2. `step_2.md` — move `bot_config`, split `test_bot_config.py`.
3. `step_3.md` — move `launch_bot_records`, split `test_launch_bot_records.py`, final acceptance checks.

Each step is one commit and leaves all tests passing.

## Acceptance (from the issue)

- `check_file_size(max_lines=650)` passes for every file listed above.
- Compact diff against the base branch shows only moves, imports and the allowed edits.
- Collect-only counts match the "After" column above.
- mypy, ruff, pytest (unit **and** `hub_ui_integration`), pylint, vulture, lint-imports, tach pass.
