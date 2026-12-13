# Summary — #1785 Epics: ignore their status label, show sub-issue progress, "close the epic"

## Goal

Epics keep the `status-*` label GitHub gave them (`status-01:created` for most).
mcp-coder **ignores** that label: it never deletes it, never shows it, never acts on
it. A new bool flag `ignore_status` on `ignore_labels` entries marks the labels that
do this (`Epic`, `Overview`). The hub shows the label in the Status cell, gives the
epic's own Next Action (`—` / `close the epic`), shows `(done/total)` after the title of
every parent row, and `/approve` refuses such issues.

## Architectural / design changes

| Area | Change | Why this shape |
|---|---|---|
| Config (`label_config.py`) | `IgnoreLabel.ignore_status: bool = False`; accessor `get_ignore_status_label_names()`; validation: the flag must be a bool on ignore labels and is rejected on workflow and hub labels. | Same pattern as the existing `epic` / `favourite` flags. |
| Label catalogue (`hub/core/labels.py`) | One method `LabelCatalogue.ignore_status_label(labels) -> IgnoreLabel \| None`: the first `ignore_status` spec in `labels.json` order that the issue carries, with `name` as written on the issue. | Reuses `ignore_specs` (already in file order); no new field. Every hub consumer calls this one method. |
| One switch (`assess/status.py`) | `StatusContributor` checks the method first. On a match it sets the new cell `IGNORED_STATUS: CellKey[IgnoreLabel]` and leaves `status`, `category`, `status_labels` empty. | Every status-driven rule (attention, Jenkins mismatch, priority, PR cell, work order, Show toggles, assign confirm, Status sort, bot/merged branches) already skips rows without a status — no per-rule checks. |
| Status column (`columns/basic.py`) | Text, filter value, chip and tooltip fall back to the `IGNORED_STATUS` cell (name, colour, description). Sort unchanged → no-status bucket. | |
| Row selectors | `select_active`: an issue with an `ignore_status` label is picked only when open and assigned to me (the `status_rows` pick stays). `select_kept_merged`: its merged-status label is not counted for such an issue. | These two read labels directly, so the switch does not reach them. |
| Repo dialog (`settings_ui.py`) | Chore list shows the `ignore_status` label name before falling back to `get_issue_status()`. | |
| Next Action (`assess/next_action.py`) | New branch after the held branch: an issue with the `IGNORED_STATUS` cell returns `close the epic` (yellow) when `links.progress` done == total, else `—`. | Such an issue that is not held is always a parent (`Epic`/`Overview` hold non-parents), so no `is_parent` check is needed. Non-parents keep the hold text; context rows keep a blank cell (existing rule). |
| Sub-issue counter | `EpicContributor` sets cell `PROGRESS: CellKey[tuple[int, int]]` from `links.progress`; Title column text appends ` (done/total)`. `HubTreeModel._row_data` no longer appends `node.summary`; `groups.py` sets `summary=None` on issue-headed nodes; label-only headers (`_label_data`) keep it. | Counter lives on the row, so every parent row shows it once (nested sub-epics, implementation parents, header rows). `GroupNode.summary` then only holds label-only header text. |
| `/approve` Action (`define_labels_actions.py`) | Generated script embeds the lower-cased `ignore_status` names and, before the promotion lookup, refuses with `⚠️ Not promoted: label <name> replaces the status`. | Names come from `labels.json`, no hard-coding. |
| `/issue_approve` skill | Stops for an issue carrying `Epic` or `Overview`; a test keeps those names equal to `labels.json`. | The skill runs in repos without `labels.json`. |

Unchanged on purpose: `label-new-issues.yml`, existing epics' labels,
`links.py`, priority rank 1 and `unowned` (already skip ignore labels).

## Files created or modified

### Source
- `src/mcp_coder/config/label_config.py` — flag, accessor, validation
- `src/mcp_coder/config/labels.json` — `"ignore_status": true` on `Overview`, `Epic`
- `src/mcp_coder/config/labels_schema.md` — Ignore-label Fields table and example
- `src/mcp_coder/hub/core/labels.py` — `LabelCatalogue.ignore_status_label`
- `src/mcp_coder/hub/core/assess/status.py` — `IGNORED_STATUS` cell, the switch
- `src/mcp_coder/hub/core/columns/basic.py` — Status column fallback, Title counter
- `src/mcp_coder/hub/core/rows/basic.py` — `select_active`
- `src/mcp_coder/hub/core/rows/merged.py` — `select_kept_merged`
- `src/mcp_coder/hub/core/settings_ui.py` — chore list status
- `src/mcp_coder/hub/core/assess/next_action.py` — epic branch, constants
- `src/mcp_coder/hub/core/assess/epic.py` — `PROGRESS` cell
- `src/mcp_coder/hub/ui/tree_model.py` — drop the row-summary append
- `src/mcp_coder/hub/core/groups.py` — no summary on issue-headed nodes
- `src/mcp_coder/cli/commands/define_labels_actions.py` — `/approve` guard
- `.github/workflows/approve-command.yml` — regenerated
- `.claude/skills/issue_approve/SKILL.md` — refusal

### Tests
- `tests/config/test_label_config_ignore.py`
- `tests/hub/catalogue_config.py`, `tests/hub/builders.py` (docstring)
- `tests/hub/core/test_labels.py`
- `tests/hub/core/assess/test_status.py`
- `tests/hub/core/assess/test_ignore_status.py` (new: acceptance through the real contributors and the bundled `labels.json`)
- `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/rows/test_basic.py`, `tests/hub/core/rows/test_merged.py`
- `tests/hub/core/test_settings_ui_repo_extras.py`
- `tests/hub/core/assess/test_next_action_status.py`
- `tests/hub/core/assess/test_epic.py`
- `tests/hub/ui/test_tree_model.py`, `tests/hub/core/test_groups.py`
- `tests/cli/commands/test_define_labels_actions.py`
- `tests/config/test_issue_approve_skill_table.py`

### Docs
- `docs/getting-started/label-setup.md` — ignore-label table, generator output
- `docs/repository-setup/github.md` — generator output
- `docs/hub/open-decisions.md` — D-20
- `docs/hub/data-model.md`, `docs/hub/data-inventory/work-groups.md` — counter
- `docs/processes-prompts/processes/01-issue-discussion.md`

## Steps
1. Config: `ignore_status` flag, validation, accessor, `labels.json`, schema docs
2. Hub status switch: catalogue method, `StatusContributor`, Status column, D-20
3. Row selectors: `select_active`, `select_kept_merged`
4. Repo dialog chore list
5. Next Action for `ignore_status` parents
6. `(done/total)` counter on every parent row
7. `/approve` Action guard, regenerated workflow, doc snippets
8. `/issue_approve` skill refusal and process doc
