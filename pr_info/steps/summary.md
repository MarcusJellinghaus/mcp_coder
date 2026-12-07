# Summary — Hub: Launch bot (coordinator cycle in the hub), issue #1575 (F4)

## Goal

The hub's **Launch bot** toggle runs the same coordinator dispatch cycle as the
scheduled `mcp-coder coordinator --all` job, over the enabled repos. G1's
`run_dispatch_cycle` (with G6's dispatch lock and park gate inside) is reused
unchanged; F4 adds only the hub side: a `Cycle`, two toggle registrations, a
footer segment, log lines, label replacements without a GitHub read, and docs.

## Architectural / design changes

- **New cycle `LaunchBotCycle`** (`hub/core/cycles/launch_bot.py`), registered in
  `CYCLES`: `name="launch_bot"`, `toggle="bot"`, `cost="github"` (F14 may stretch
  it), interval 1 min. Wired as
  `LaunchBotCycle(dispatch=run_dispatch_cycle, client_factory=create_jenkins_client)`;
  tests inject fakes for both. The engine (`engine.py`, untouched) already:
  - empties the repo set under `--no-launch` / global toggle off (`cycle_repos`),
  - runs a cycle once per interval, never twice at once,
  - sets the stop event when the repo set becomes empty (toggle off),
  - joins cycle workers on `stop()` (hub close waits for a started dispatch),
  - pauses on `CycleResult.rate_limit` and logs it once.
- **One call per cycle** over all usable repos, in config order:
  `dispatch(names, client, force_refresh=False, log_level="INFO",
  delay=get_dispatch_delay_seconds(), stop=ctx.stop, records=records, owner="hub")`.
- **One config check** `bot_config_error(repo) -> str | None`
  (`load_repo_config` + `validate_repo_config`, returns the `ValueError` text). Used
  by the cycle (skip repo, warn once per `(repo, message)` per hub run) and by the
  repo dialog entry (`RepoSetting.disabled`, reason as tooltip).
- **One error handler**: rate limit → `CycleResult(rate_limit=…)`;
  `JenkinsError` / `DispatchLockError` / `ValueError` → summary + a WARNING line
  only when the error changes (same rule as the lock-skip line; recovery logged
  once at INFO); anything else re-raises → `CycleState.last_error`. Replacement
  issues are returned on every handled path, errors included.
- **Summary global fact is plain text**: `BOT_SUMMARY: PartKey[str]`
  (`"2 started"`, `"lock held by coordinator"`, `"lock held by unknown holder"`,
  `"rate limited"`, `"failed: <message>"`, `"no repo with executor settings"`).
  `Fact.fetched_at=None` (no age-based staleness; the footer takes the time from
  `CycleState.last_run`).
- **Lock-skip lines only on change**: one string `"lock held by <owner|unknown holder>"`
  (or `None` when not skipped) is compared with the last one stored on the instance;
  `pid` / `started` never enter it. The same string is the summary.
- **Records → log lines + replacement issues** (R-72, R-83) in one loop, run in a
  `finally` so a raising dispatch still logs what was collected:
  - each record resolves to an `(old, new)` label pair from the snapshot issue:
    dispatch → `WORKFLOW_MAPPING` label → its `next_label`; park → `promotes_to`
    label → its `promotes_to_when_blocked` (`get_promotions`);
  - one copy-on-write `_swap(issue, old, new)` (pattern of `_apply_escalations`);
  - no replacement for `STARTED_LABEL_RATE_LIMITED`, or when no pair resolves
    (e.g. escalated + dispatched in one run: next `issue_cache` poll fixes it);
  - replacement `Fact.fetched_at = ctx.snapshot.repos[name].last_fetched`, so the
    next poll still wins the newer-read merge;
  - log format `<repo>#<n> <kind>[: reason]` on logger `mcp_coder.hub.bot`, kind =
    `DispatchResult.value` or `parked`; `CycleResult.log_lines` stays empty.
- **Logger levels** set in `hub/ui/app.py` `run_hub` (process entry, restored on
  return): the four coordinator-side loggers at `WARNING`. Repeating WARNINGs go
  through the existing `warn_once` filter: `warn_once` gets a `BOT_PATH_LOGGERS`
  tuple and its default logger list becomes `SESSION_PATH_LOGGERS + BOT_PATH_LOGGERS`,
  so `engine.start()` installs it with no engine change.
- **Registrations**: `ToolbarToggle("launch_bot", "Launch bot", 40, "launch.bot")`
  and `RepoSetting` `LAUNCH_BOT` (`repos.{repo}.bot`, `disabled=bot_config_error`),
  both with the "both" mode caveat tooltip. New optional field
  `RepoSetting.disabled`; `RepoDialog` ORs it with the `--no-launch` rule.
- **Footer segment** `LAUNCH_BOT_SEGMENT` (`hub/core/footer/launch_bot.py`):
  `Bot HH:MM · <summary>`; the cycle's `last_error` instead when set; hidden until
  the cycle has run.
- **Test guard**: autouse fixture `bot_wiring` in `tests/hub/conftest.py` records the
  registered instance's original `dispatch` / `client_factory` (returned, so the
  `CYCLES` pinning test asserts the wiring), then replaces them with recorders
  that fail the test.

## Files

Created:
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot.py` (steps 2 and 3)
- `tests/hub/core/footer/test_launch_bot.py`
- `tests/hub/ui/test_launch_bot_ui.py`

Modified:
- `src/mcp_coder/hub/core/cycles/__init__.py` — `CYCLES` entry
- `src/mcp_coder/hub/core/footer/__init__.py` — `SEGMENTS` entry
- `src/mcp_coder/hub/core/settings_ui.py` — `RepoSetting.disabled`, `LAUNCH_BOT`
- `src/mcp_coder/hub/core/ui_registry.py` — `launch.bot` toggle, `LAUNCH_BOT_TOOLTIP`
- `src/mcp_coder/hub/core/warn_once.py` — `BOT_PATH_LOGGERS`, default list
- `src/mcp_coder/hub/core/sources/issue_cache.py` — docstring only
- `src/mcp_coder/hub/ui/repo_dialog.py` — `disabled` reason
- `src/mcp_coder/hub/ui/app.py` — logger levels in `run_hub`
- `tests/hub/conftest.py` — guard fixture
- `tests/hub/core/test_settings_ui.py`, `tests/hub/core/test_ui_registry.py`,
  `tests/hub/core/footer/test_basic.py`, `tests/hub/core/test_warn_once.py` — pinning
- `tests/hub/ui/test_repo_dialog.py`, `tests/hub/ui/test_window_chrome.py`,
  `tests/hub/ui/test_app.py`
- `docs/hub/architecture.md` (§4), `docs/hub/data-model.md` (§5.1, §5.2)

Not touched: `src/mcp_coder/hub/core/engine.py` (line limit; F1 splits it),
`src/mcp_coder/workflows/coordinator/*` (reused unchanged).

## Steps

1. `RepoSetting.disabled` + `RepoDialog` use.
2. `LaunchBotCycle` core: repo filter, dispatch call, errors, summary, lock-skip lines; `CYCLES`; guard fixture.
3. Records → log lines and replacement `IssueData`.
4. Logger levels in `run_hub` + `warn_once` bot loggers.
5. Registrations: `launch.bot` toolbar toggle and `LAUNCH_BOT` repo setting; pinning tests.
6. Footer segment.
7. Docs.
8. `hub_ui_integration` test.

## Checks per step

`mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`,
`mcp__mcp-tools-py__run_pytest_check` (fast unit set, `-n auto`), plus
`run_lint_imports_check` when imports change, and `run_format_code` before the commit.
Steps touching `tests/hub/ui` also run `markers=["hub_ui_integration"]`.
