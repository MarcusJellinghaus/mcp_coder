# Summary — #1660 Hub: UI polish — layout, links, footer, group symbols, Session column, Repos table

Issue: #1660 (epic #1666). Design docs: `docs/hub/` (`requirements.md`, `architecture.md`, `open-decisions.md` D-03, D-94).

Display-only polish of the hub window plus one local action (reopen a closed session: git on the session folder + VS Code launch). No GitHub writes. Every decision stays in `hub.core` (Qt-free); `hub.ui` renders and dispatches.

## Decisions taken while planning

- **Session column position:** `PR | Jenkins | Session | Next Action` (Session `order=47`, between Jenkins `45` and Next Action `50`).
- **KISS choices** (all keep the issue's requirements):
  - One tree-wide item delegate (`CellDelegate`) draws the inline button, the status chip and link cells and gives the tree-wide row-height size hint.
  - `FooterSegment` carries `zone`; `publish.py` copies the segment's `id` and `zone` onto each `FooterItem`, so renderers stay unaware of them.
  - Reopen locking: `SESSIONS_LOCK` for the whole run with `DETECTION_LOCK` nested only around the re-assessment (same lock order as `session_change_locks`), no new lock helper.
  - `SW_RESTORE` as the numeric constant `9` (no new pywin32 module, no deptry map change).
  - Reset layout and Help → Legend are added directly by `HubMainWindow` after the extensions are installed (last in View / last menu); no menu-ordering mechanism.
  - Startup defaults and Reset layout share one `apply_default_layout()`.
  - Group header band and bold come from model roles (`BackgroundRole` / `FontRole`), relation symbols from the model's Title text — no delegate code for them.
  - Hover highlight: no code (the Windows style draws row hover with `SelectRows` and mouse tracking on); manual check only.
  - Repos table: `GITHUB_LINK` (the only `kind="link"` setting) becomes the first registry column (short header "Repo"); the `link` widget kind shows the repo name as link text. Every column comes from `REPO_SETTINGS`.
  - Zoom = one font size factor for tree, footer and Repos dialog; column widths = stored base widths × zoom. Zoom is saved together with the table state by the existing debounced save.

## Architectural / design changes

### Core (Qt-free, `hub/core`)
- **`ColumnSpec`** (`columns/base.py`):
  - `double_click: tuple[str, ...]` — action ids; the first applicable one wins (was `str | None`).
  - `link: Callable[[RowView], str | None] | None` — the `#N` link text inside the cell text; a link click runs the first applicable `double_click` action.
  - `chip: Callable[[RowView], str | None] | None` — `#rrggbb` chip colour (Status column).
  - `refusal: Callable[[RowView], str | None] | None` — text shown in the footer when a double-click finds no applicable action (Session column).
- **Column order:** Repo 10, Issue 20, Title 30, Status 40, PR 44, Jenkins 45, Session 47, Next Action 50, Tasks 60 (distinct orders; PR before Jenkins per the issue comment).
- **Hold markers:** `⊘` = open blocker (`BlockerHold`), `⏸` = ignore label (`LabelHold` or plain `HoldReason`), both = `⊘⏸`. The Issue tooltip explains the hold, then the URL.
- **Relation cell:** new `RelationsContributor` (`assess/relations.py`) writes `RELATIONS` (`↳` sub-issue of, `⇢` blocked by, `⇠` blocks), only for edges whose other end has the same `LinkIndex.components` group key. The tree model shows them on child rows outside Favourites.
- **Footer:** `FooterItem` gains `id` and `zone` (`"left" | "centre" | "right"`). Zones: left = last fetch, engine state, rate limit; centre = sessions, bot, Jenkins; right = CPU, filters. Distinct orders.
- **Bot summary:** `BOT_SUMMARY` becomes a structured `BotSummary` (kind + count + flags + detail); the footer segment renders text and one tooltip per case. Unhandled errors stay on `CycleState.last_error`.
- **Session column:** `SessionCell` gains `known`, `text`, `lines` (Folder / Git / VS Code tooltip lines) and `refusal`; `open_mode` becomes `"show" | "reopen" | "launch" | "intervention"`. The Folder / Git / VS Code why-lines leave the Next Action tooltip (revises D-03).
- **Actions:** new `SHOW_SESSION` (normal pool, allowed under `--no-launch`); `OPEN_SESSION` loses its `"workspace"` mode and applies only to `"launch"` / `"intervention"`; new `REOPEN_SESSION` (label "Open session", shares `_open_run` / `_open_confirm`, long-running pool) applies only to `"reopen"` (hidden under `--no-launch`). Session `double_click = (SHOW_SESSION.id, REOPEN_SESSION.id)`, so an empty Session cell runs nothing. Deliberate behaviour change per D-94 (stated in the issue).

### Orchestration (`workflows/vscodeclaude`)
- `IssueState.is_ineligible` (additive), set in `assess_issue_state`.
- New `session_reopen.py`: pure `reopen_refusal(assessment, issue_number)`, `reopen_copy(session, status)`, and `reopen_closed_session(session, assessment, cached_issues_by_repo)` reusing `restart_closed_sessions` (RESTART path) or `launch_vscode` + `update_session_pid` (dirty path).
- `restart_closed_sessions` gains an optional `skip_reasons: dict[str, str]` sink.
- `sessions.py`: `clear_session_last_active(folder)` (prevents a double launch by a waiting cycle).
- `detection.py`: lock-free, uncached `find_session_window(issue_number, repo) -> int | None` and `bring_window_to_front(hwnd) -> bool`; the title check is factored out of `_title_binds` into `_title_matches`.

### UI (`hub/ui`)
- `CellDelegate` (renamed from `InlineButtonDelegate`, tree-wide): inline button, status chip, link painting, row-height size hint, link hit-test via a viewport event filter (hand cursor, single-click open on release, no double open).
- `FooterBar` (`footer.py`): one permanent status-bar widget with three zones, labels updated in place by id, a red message slot replacing "Last fetch" for 10 s.
- `chrome.py`: palette-derived tint on menu bar / toolbar + a thin line under the toolbar (widget-level stylesheets only).
- `layout.py`: Title takes the leftover viewport width (min 200 px × zoom), sized on tree-viewport resize; Title width is never persisted.
- `zoom.py`: zoom steps, Ctrl+wheel filter, zoomed font helper.
- Tree: `setTreePosition(<title>)`, indent 11 px, rows ~8 px taller, View → Reset layout, Help → Legend, group header band + bold.
- Repos dialog: a `QTableWidget`, one row per repo, columns from `REPO_SETTINGS` (`short_label` header, full `label` as header tooltip).

## Files

### Created
- `src/mcp_coder/hub/core/assess/relations.py`
- `src/mcp_coder/hub/core/columns/session.py`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`
- `src/mcp_coder/hub/ui/footer.py`
- `src/mcp_coder/hub/ui/chrome.py`
- `src/mcp_coder/hub/ui/layout.py`
- `src/mcp_coder/hub/ui/zoom.py`
- `tests/hub/core/assess/test_relations.py`
- `tests/hub/core/columns/test_session.py`
- `tests/workflows/vscodeclaude/test_session_reopen.py`
- `tests/hub/ui/test_footer.py`, `tests/hub/ui/test_chrome.py`, `tests/hub/ui/test_layout.py`, `tests/hub/ui/test_zoom.py`, `tests/hub/ui/test_link_cells.py`

### Modified
- `src/mcp_coder/hub/core/`: `columns/base.py`, `columns/basic.py`, `columns/pr.py`, `columns/jenkins.py`, `columns/__init__.py`, `model.py`, `publish.py`, `footer/base.py`, `footer/basic.py`, `footer/rate_limit.py`, `footer/sessions.py`, `footer/launch_bot.py`, `footer/jenkins.py`, `footer/filters.py`, `cycles/launch_bot.py`, `assess/__init__.py`, `assess/interactive_session.py`, `assess/next_action.py`, `actions/__init__.py`, `actions/sessions.py`, `interactive.py` (docstring), `settings_ui.py`
- `src/mcp_coder/workflows/vscodeclaude/`: `types.py`, `assessment.py`, `session_restart.py`, `sessions.py`, `detection.py`
- `src/mcp_coder/hub/ui/`: `main_window.py`, `tree_model.py`, `delegate.py`, `persistence.py`, `repo_dialog.py`
- Tests next to each changed module (`tests/hub/core/...`, `tests/hub/ui/...`, `tests/workflows/vscodeclaude/...`)
- Docs: `docs/hub/open-decisions.md` (D-03), `docs/hub/requirements.md` (R-10, R-11), `docs/hub/data-model.md`, `docs/hub/data-inventory/session.md`, `snapshot-footer.md`, `status-label.md`, `holds.md`, `row-view.md`

## Steps

1. Column order, tree decoration in Title, `double_click` as id tuple
2. Hold markers split by cause + Issue tooltip
3. Relation symbols in the Title of group children
4. Footer items carry id and zone
5. Bot summary and Jenkins footer texts
6. Reopen eligibility (`IssueState.is_ineligible`, `reopen_refusal`)
7. Session column and cell
8. Show session (bring the VS Code window to front)
9. Reopen a closed session
10. Footer widget with three zones
11. Window chrome
12. Tree-wide cell delegate and taller rows
13. Status chip
14. Link cells
15. Group header band and bold
16. Fit-to-screen and View → Reset layout
17. Zoom
18. Legend and Help → Legend
19. Repos dialog as a table

## Checks (every step)

```
mcp__mcp-tools-py__run_format_code
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration"])
mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])
```

The `hub_ui_integration` run is required for every step: column order, footer and model changes break UI tests that assume the old layout. New dataclass fields that vulture reports as unused go into `vulture_whitelist.py`.

## Manual checks on real Windows (not automatable offscreen)
- Menu bar / toolbar tint shows under the Vista style; else keep only the separator line (step 11).
- Row hover highlight is drawn by the style (step 15).
- Glyphs `✓ ✗ ▶ ⊘ ⏸ ↳ ⇢ ⇠` render monochrome in the default UI font.
- Show session brings a minimised VS Code window to the front (step 8).
