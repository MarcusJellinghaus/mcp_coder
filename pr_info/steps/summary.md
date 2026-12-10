# Summary — #1727 keep issues merged during this hub run visible as `#<pr> · merged`

Part of epic #1719. Blocker #1720 (PR health for every active issue) is merged.

## Goal

An issue that this hub run saw open and picked by the `active` selector, and that then closes through a merge, keeps its row:

- the row is greyed, has an empty Next Action and `Attention.NONE`, and sorts last;
- the PR cell shows `#<pr> · merged` and links to the PR (double-click → `open_pr`);
- the row stays in every scope (`active`, `groups`, `all`) until **Dismiss merged/closed issue** (one row), **View → Clear merged rows** (all) or a hub restart removes it;
- the footer shows `merged: N` while N > 0.

The PR number comes from the hub's own memory (the last number `pr_health` reported while the issue was open). It is never looked up on GitHub.

"Merged" means either of these:

- the `merged` status label (`status-99`);
- the issue closed while the hub remembered a PR for it. This covers hand-made PRs whose `Closes #N` leaves the label as it was.

Issues closed without either (closed as not planned, closed by hand) drop out as they do today. Issues merged before the hub started never appear.

## Architectural / design changes

### New per-issue memory (`RowMemory`, in-process, lost on restart)

| Field | Written by | Meaning |
|-------|-----------|---------|
| `seen_active_open: bool = False` | engine (`EngineState.record_seen_active`), after every full build, for scope rows with `"active"` in `selected_by` and state `open` | "this run saw the issue open and active". **Dismiss / Clear reset it to `False`.** A closed issue never sets it again, so a dismissed row stays gone; a reopened issue sets it again. |
| `last_pr_number: int \| None = None` | `pr_health` source, via `SourceResult.memory` (one update per fact with `value.pr_number is not None`) | last open PR number seen. Never cleared: not by a `None` result, not by an errored result. |

There is no separate `dismissed` field: resetting the marker does the same job.

### New row selector `kept_merged` (`hub/core/rows/merged.py`)

- Runs in scopes `active`, `groups` and `all` (like `ACTIVE_SELECTOR`), order 110.
- Picks issues that:
  - are closed;
  - have `seen_active_open` set;
  - have `last_pr_number` set **or** carry exactly one status label whose catalogue `internal_id` is `merged`, read from the cached labels.
- A kept row is a context row (`"active"` did not pick it). Helper `is_kept_merged(row)`: the selector picked the row and `"active"` did not. It is used by view modes, the footer and the actions.
- Contributors recognise kept rows by `draft.context and issue["state"] == "closed"` (helper `is_kept_closed` in `assess/kept_merged.py`). This is equivalent because every other selector except `active` picks open issues only.

### Display

- **New contributor `kept_merged`** (order 300, appended last to `CONTRIBUTORS`). For kept rows it sets `attention = Attention.NONE`, clears `attention_reasons` and sets `rank = (6, 0)` (after every other rank). It runs after every contributor that raises attention on context rows (`status` 100, `attention` 120, `jenkins_mismatch` 200) and after `priority` (250).
- **`view_modes.is_dimmed`:** kept rows are dimmed in every mode (greyed text).
- **`pr_cell`:**
  - A kept row ignores any leftover `PR` fact, so its cell never has `merge_ready` and the row never offers Merge.
  - A row has the `merged` flag when its label is `merged`, or when it is a kept row with a remembered PR.
  - When a row has the `merged` flag and no open PR, the cell gets `number = last_pr_number` and the URL `https_url/pull/N`. This also covers open `status-99` rows. Without a remembered number the cell shows `merged`, as today.

### Removal and footer

- Row action `dismiss_merged` ("Dismiss merged/closed issue"): applies only to kept rows, never to open issues or closed session rows. Returns `ActionResult.memory` resetting the marker.
- Global action `clear_merged` ("Clear merged rows") plus a View `MenuEntry`: one reset per kept row in `ctx.snapshot.scope_rows`.
- Footer segment `kept_merged` (left zone, order 32): `merged: N` over the scope rows, hidden when N is 0.
- No timer and no persistence.

### Surviving a full cache refresh

- `build_cached_issues_by_repo` (`workflows/vscodeclaude/cycle.py`) gets an optional `extra_issues: Mapping[str, Collection[int]]` (repo full name → issue numbers). It is folded into the existing per-repo session numbers that are passed as `additional_issues`.
- The `issue_cache` source passes the scope-row keys of the last snapshot that are in `ctx.active_keys` or closed, i.e. the kept keys plus the active keys. That covers:
  - kept rows;
  - active issues that closed just before a full refresh.
  Open context rows (e.g. every open issue in the All view) are not passed. No import from `rows` is needed.
- Open issues cost no extra request (`get_all_cached_issues` does not fetch cached ones up front on a full refresh, and fetches only uncached or stale ones on incremental runs).

### Accepted limitation (documented)

`IssueData` has no merge info, so an issue closed by hand after its PR was closed unmerged can show `#<pr> · merged`.

## Files

### Created

- `src/mcp_coder/hub/core/rows/merged.py` — selector `KEPT_MERGED_SELECTOR`, `is_kept_merged`
- `src/mcp_coder/hub/core/assess/kept_merged.py` — `KeptMergedContributor`, `is_kept_closed`
- `src/mcp_coder/hub/core/actions/kept_merged.py` — `DISMISS_MERGED`, `CLEAR_MERGED`
- `tests/hub/core/rows/test_merged.py`
- `tests/hub/core/assess/test_kept_merged.py`
- `tests/hub/core/actions/test_kept_merged.py`

### Modified

- `src/mcp_coder/hub/core/memory.py` — two `RowMemory` fields
- `src/mcp_coder/hub/core/state.py` — `EngineState.record_seen_active`
- `src/mcp_coder/hub/core/engine.py` — call it in `_publish`
- `src/mcp_coder/hub/core/sources/pr_health.py` — memory updates for `last_pr_number`
- `src/mcp_coder/hub/core/rows/__init__.py` — register the selector
- `src/mcp_coder/hub/core/assess/__init__.py` — register the contributor
- `src/mcp_coder/hub/core/view_modes.py` — dim kept rows
- `src/mcp_coder/hub/core/assess/pr_cell.py` — remembered PR number rule, docstrings
- `src/mcp_coder/hub/core/actions/open_pr.py` — docstrings only
- `src/mcp_coder/hub/core/actions/__init__.py` — register the actions
- `src/mcp_coder/hub/core/ui_registry.py` — View `MenuEntry`
- `src/mcp_coder/hub/core/footer/basic.py`, `src/mcp_coder/hub/core/footer/__init__.py` — footer segment
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — `extra_issues` parameter
- `src/mcp_coder/hub/core/sources/issue_cache.py` — pass the scope-row keys
- Tests:
  - `tests/hub/core/test_state.py` and an engine test (e.g. `tests/hub/core/test_engine_sources.py`)
  - `tests/hub/core/sources/test_pr_health.py`
  - `tests/hub/core/rows/test_basic.py` (`ROW_SELECTORS` pin)
  - `tests/hub/core/assess/test_next_action.py` (contributor spec pin)
  - `tests/hub/core/test_view_modes.py`
  - `tests/hub/core/assess/test_pr_cell.py`
  - `tests/hub/core/actions/test_open_pr.py`
  - `tests/hub/core/test_ui_registry.py` (`MENU_ENTRIES` pin)
  - `tests/hub/core/footer/test_basic.py` (`SEGMENTS` pin)
  - `tests/workflows/vscodeclaude/test_cycle.py`
  - `tests/hub/core/sources/test_issue_cache.py`
- Docs: `docs/hub/data-model.md`, `docs/hub/architecture.md`, `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/row-view.md`

## Steps

1. `RowMemory` fields and the engine's seen-active marker
2. `pr_health` remembers the last PR number
3. `kept_merged` row selector
4. Kept-row display: contributor (attention, rank) and dimming
5. `pr_cell` shows the remembered PR number
6. Dismiss and Clear actions plus the View menu entry
7. `merged: N` footer segment
8. Kept rows survive a full cache refresh
9. Docs

## Conventions for every step

- TDD: write the tests first, then the code.
- One commit per step.
- Run `mcp__mcp-tools-py__run_format_code` before committing.
- Checks: `run_mypy_check`, `run_ruff_check`, and `run_pytest_check` on the changed modules' test files with the unit marker filter from `.claude/CLAUDE.md`.
- Code comments and docstrings say what the code does, not which issue changed it.
