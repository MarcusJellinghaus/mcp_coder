# Summary — Hub: issue history view (#1583)

Part of epic #1561 (step F10). A row's **History** context-menu entry opens one
non-modal dialog per issue with an interleaved timeline: every `status-*`
label change (paired `from → to`, with actor), closed / reopened events, and
every executor-job Jenkins build of the issue (step, number, start, duration,
result, console link). Data is fetched only when the action runs; nothing is
cached.

## Architectural / design changes

- **New pure + fetch module `hub/core/history.py`** (Qt-free, no
  `jenkins_tools` import):
  - Pure part: entry types `StatusChange | StateChange | BuildEntry`
    (`HistoryEntry`), `build_history(label_events, builds)` (status-label
    pairing within `STATUS_PAIR_WINDOW_SECONDS = 5`, order-independent,
    same-actor preferred; sort by time, changes before builds at equal time),
    and the hub's own text formatter (`entry_text`, `console_url`, local time).
  - Fetch part: `load_history(registry, repo_name, key, paused_until) ->
    HistoryPayload`. Two independent parts, each in its own `try`:
    GitHub (`IssueManager.get_issue_events(event_types=…)`, skipped during an
    engine rate-limit pause) and Jenkins (`get_builds_overview([executor job],
    100)` filtered by F2's `build_issue`). A failing part becomes a reason
    string in the payload; the other part still shows.
- **New row action `HISTORY`** (`hub/core/actions/issue_history.py`):
  `id="history"`, `order=130`, `inline=False`, `busy_label="loading history…"`,
  appended last to `ACTIONS` (the context menu follows list position). Runs on
  the normal action pool; returns `ActionResult(ok=True, payload=HistoryPayload)`
  — `ok=True` even when both parts fail. Uses the existing H1a action
  registry and `ActionResult.payload`; no engine change.
- **New UI handler + dialog `hub/ui/history_dialog.py`**: registered as
  `UI_ACTIONS["history"]`. One `QTextBrowser` with HTML; failing parts greyed
  with their reason; console links open via `QDesktopServices.openUrl`.
  Module-level registry `DIALOGS: dict[IssueKey, HistoryDialog]` (entries
  dropped on `finished` / `destroyed`): running History again for an open
  issue replaces the content and raises that dialog.
- **Shim**: `IssueIdentityMismatchError` re-exported through
  `mcp_coder.mcp_workspace_github` (export count 50 → 51).
- **No caching, no snapshot change**: history never enters `HubSnapshot`,
  `RowMemory` or a cache file.

## Design decisions (KISS)

- Fetch code calls `IssueManager` / `create_jenkins_client` directly; tests
  monkeypatch the module attributes (same pattern as `refresh_issue`). No
  injectable factories.
- `history.py` must **not** import `hub.core.engine_actions` (import cycle via
  `actions/__init__` → `issue_history` → `history`); it converts times itself.
- Event times: `created_at` parsed with `datetime.fromisoformat` to aware UTC
  (naive → UTC). An empty or unparseable `created_at` → the event is skipped,
  so every entry's `at` stays a non-optional `datetime`.
- Running builds show "running" (no "waiting for an agent" variant).
- Payload carries final display strings for errors and the Jenkins note; the
  dialog only lays them out. The payload has no issue key (the handler gets it).
- Any exception inside a part (incl. `@log_function_call` failures) greys that
  part with `str(exc)`; rate limits get "rate limited until HH:MM"
  (`footer.base.hhmm`, local time) or "rate limited (reset time unknown)".

## Files created / modified

Created:
- `src/mcp_coder/hub/core/history.py`
- `src/mcp_coder/hub/core/actions/issue_history.py`
- `src/mcp_coder/hub/ui/history_dialog.py`
- `tests/hub/core/test_history.py` (pure part, step 2)
- `tests/hub/core/test_history_fetch.py` (fetch part, step 3)
- `tests/hub/core/actions/test_issue_history.py`
- `tests/hub/ui/test_history_dialog.py`

Modified:
- `src/mcp_coder/mcp_workspace_github.py` (export)
- `tests/test_mcp_workspace_github_smoke.py` (count 51)
- `src/mcp_coder/hub/core/actions/__init__.py` (append `HISTORY`)
- `tests/hub/core/actions/test_refresh_issue.py` (row-menu test)
- `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS["history"]`)
- `tests/hub/ui/conftest.py` (gets the `opened_urls` fixture)
- `tests/hub/ui/test_desktop.py` (its `opened_urls` fixture moves to conftest)
- `docs/hub/data-model.md` (§4.13 `StateChange`)
- `docs/hub/requirements.md` (R-10)
- `docs/hub/open-decisions.md` (D-03)
- `docs/hub/data-inventory/jenkins.md` (row `issue_builds`)

## Steps

1. Shim export of `IssueIdentityMismatchError`.
2. Pure core `history.py`: types, `build_history`, formatter; docs §4.13, R-10, D-03.
3. Fetch part of `history.py`: `HistoryPayload`, `load_history`; docs `jenkins.md`.
4. Action `HISTORY` + registration + row-menu test.
5. Dialog + `UI_ACTIONS` handler + `hub_ui_integration` test.

## Checks (every step)

`run_pylint_check`, `run_pytest_check` (fast unit set, `-n auto`),
`run_mypy_check`, `run_lint_imports_check`; `run_format_code` before the commit.
