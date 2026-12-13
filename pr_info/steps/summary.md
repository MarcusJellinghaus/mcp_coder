# Summary — #1806: PRs without issue: group header attention, Merge, dependabot actions, PR-mode combo, tray counter matches the window

## Goal

- A collapsed group shows the attention of its rows (tint + count) on its header.
- PR rows without an issue can be merged (right-click), and dependabot PR rows can be asked to rebase / recreate.
- The PR mode (Mine / All / None) is on the toolbar, default **All**.
- The tray counts what the window shows (`snapshot.rows`) and says "N issues, M PRs need attention".

The issue text (#1806) is the full specification; this plan follows its "Changes", "Constraints & Rationale" and "Decisions" sections.

## Architectural / design changes

1. **One attention rule, shared by tray and group headers.** `notify.needs_attention(row)` = non-context and `attention >= RED`. The tray (`notify.compared_rows`, `attention_counts`, `top_reasons`, `diff`, `worst_level`) works on `snapshot.rows` (after Show toggles and column filters) instead of `snapshot.scope_rows`.
2. **Header attention is core data on `GroupNode`.** Two new fields with defaults, value-equal:
   - `attention: Attention = Attention.NONE` — worst level of the non-context children.
   - `attention_lines: tuple[str, ...] = ()` — one line per child that `needs_attention`, children order; the count is `len(attention_lines)`.
   A final grouping pass `groups.with_header_attention(nodes)` fills them for every node with children (children only, never the header row). It runs in `publish.build_snapshot` after `lift_favourites`. Text formatting is Qt-free in core (`groups.header_text`, `groups.header_tooltip`); `hub/ui/tree_model.py` only renders them on label-only nodes (`node.row is None`) and repaints when the fields change.
3. **PR rows carry what PR-row actions need**, so no action touches the issue path:
   - `PrCell.mergeable_state: str | None` (filled on PR rows).
   - `PR_SAME_REPO: CellKey[bool]` and `PR_NO_LAUNCH: CellKey[bool]` (defined in `assess/pr_cell.py` next to `PR_CELL`, set by `pr_rows._row`).
   - `PrRowData.same_repo: bool`, derived from `OpenPullRequest["head_label"]` (`.get`, missing → fork).
4. **New row actions** (menu only, `inline=False`):
   - `MERGE_PR` in `hub/core/actions/merge.py` — reuses `_confirm` / `_message`, calls `run_auto_merge`, returns a forced `pr_health` refresh of the row key. Never reads `snapshot.issues`, never writes labels/comments, never returns `issues=`.
   - `ASK_DEPENDABOT_REBASE`, `ASK_DEPENDABOT_RECREATE` in new `hub/core/actions/dependabot.py` — post `@dependabot rebase|recreate` via `IssueManager.add_comment`; no refresh.
5. **`pr_health` bypass covers forced PR-row keys.** `_load_caches` adds the numbers of the repo's forced keys found in `_pr_memory` to `bypass_prs`; a non-empty bypass also forces a new open-PR snapshot, so a merged PR row disappears on the forced refresh.
6. **PR-mode combo** on the toolbar ("PRs:" + Mine / All / None) next to the view-mode combo, kept in sync with View → Pull requests without issue through one helper `_show_unlinked_mode(mode)` (combo updated under `QSignalBlocker`).
7. **Default `prs.unlinked` = `all`** (settings default and the invalid-value fallback).

## Decisions taken in planning

| Topic | Decision |
|-------|----------|
| Tray tooltip | First line `mcp-coder hub: <N issues, M PRs need attention>` (zero → `mcp-coder hub: nothing needs attention`), then de-duplicated reasons, whole text ≤ `TOOLTIP_MAX` (127). |
| Tray icon number | issues + PRs. |
| Tray repaint guard | compares `(level, tooltip)`; the tooltip's first line holds both counts. |
| Start-up notification | title = the attention text, body = title + reasons (≤ `TEXT_MAX`, 256). |
| Red-row list cap | `ATTENTION_LINES_MAX = 10` lines, then `…and K more` (cap applied in `header_tooltip`). |
| `<n>` in the header text | all children of the node (context rows included); only the attention part excludes context rows. |
| Header count field | none — `len(attention_lines)`. |
| `MERGE_PR` location | `merge.py` (reuses its private helpers without cross-module private imports). |
| PR-row flags | two plain `CellKey[bool]`s in `assess/pr_cell.py` (no new dataclass; avoids an actions → pr_rows import for them). |

## Files

### Modified

| File | Step |
|------|------|
| `src/mcp_coder/hub/core/settings.py` | 1 |
| `src/mcp_coder/hub/core/sources/pr_health.py` | 1, 4 |
| `src/mcp_coder/hub/core/model.py` | 2 |
| `src/mcp_coder/hub/core/groups.py` | 2 |
| `src/mcp_coder/hub/core/notify.py` | 2, 3 |
| `src/mcp_coder/hub/core/publish.py` | 2 |
| `src/mcp_coder/hub/ui/tree_model.py` | 2 |
| `src/mcp_coder/hub/ui/tray.py` | 3 |
| `src/mcp_coder/hub/core/sources/open_prs.py` | 4 |
| `src/mcp_coder/hub/core/assess/pr_cell.py` | 4 |
| `src/mcp_coder/hub/core/pr_rows.py` | 4 |
| `src/mcp_coder/hub/core/actions/merge.py` | 4 |
| `src/mcp_coder/hub/core/actions/__init__.py` | 4, 5 |
| `src/mcp_coder/hub/ui/main_window.py` | 6 |
| `src/mcp_coder/hub/ui/window_chrome.py` | 6 |
| `src/mcp_coder/utils/user_config_template.py` | 7 |
| `docs/hub/requirements.md` | 7 |
| `docs/hub/data-model.md` | 7 |
| `docs/hub/architecture.md` | 7 |
| `docs/hub/data-inventory/hub-memory-and-settings.md` | 7 |
| `docs/hub/data-inventory/work-groups.md` | 7 |
| `docs/configuration/config.md` | 7 |

### Created

| File | Step |
|------|------|
| `src/mcp_coder/hub/core/actions/dependabot.py` | 5 |
| `tests/hub/core/actions/test_merge_pr.py` | 4 |
| `tests/hub/core/actions/test_dependabot.py` | 5 |

### Tests modified (existing files)

`tests/hub/core/sources/test_pr_health_settings.py`, `tests/hub/ui/test_pr_rows_ui.py`, `tests/hub/core/test_groups.py`, `tests/hub/core/test_publish_pr_rows.py`, `tests/hub/ui/test_tree_model_roles.py` (and any test asserting the old label-only header text), `tests/hub/core/test_notify.py`, `tests/hub/ui/test_tray.py`, `tests/hub/core/test_pr_rows.py`, `tests/hub/core/sources/test_pr_health_open_prs.py`.

## Steps

1. Default `prs.unlinked` = `all`.
2. Group header attention (core fields + pass + text helpers, tree-model rendering).
3. Tray counts `rows`, splits issues / PRs, new wording.
4. PR-row Merge (row data, `pr_health` bypass, `MERGE_PR`).
5. Dependabot rebase / recreate actions.
6. PR-mode combo on the toolbar, synced with the View submenu.
7. Docs and config template.
