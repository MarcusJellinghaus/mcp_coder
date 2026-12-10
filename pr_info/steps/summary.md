# Summary — #1731 feat(hub): sort the Status column in workflow order; groups sort by their members

Part of epic #1719.

## Goal

1. Sorting by Status follows the workflow, not the alphabetical label prefix
   (`14*` after `04`, `17*` after `07`, each failure family after its step).
2. The first click on the Status header sorts **descending** (furthest along on top);
   other columns keep ascending first.
3. A group (epic / work group) sorts by the extreme value over its header row **and**
   its children, so an epic whose most advanced sub-issue is at `10` sorts among the
   `10` rows instead of at `01`. Favourites stay pinned on top.

## Architectural / design changes

| Layer | Change | Why this shape |
|---|---|---|
| Data (`labels.json`) | New optional int field `flow` on every `workflow_labels` entry: the label's position in the workflow. Failure families share one value; ties sort by `short`. | Order is data, next to the other label facts; no code table to keep in sync. All other readers ignore unknown keys; `define-labels` sends only name, colour, description to GitHub. |
| Config validation (`config/label_config.py`) | `_validate_flow`, called from `validate_labels_config` (check 13): `int` only (`bool` rejected); a value may be shared only by labels that all have `failure: true`. | Same pattern as `_validate_attention`; runs in `define-labels` and in the bundled-file test. |
| Hub catalogue (`hub/core/labels.py`) | `StatusInfo.flow: int \| None = None`, filled with `entry.get("flow")`. | No defensive parsing: the file is bundled only and validated by tests. |
| Column spec (`hub/core/columns/base.py`) | `ColumnSpec.first_order: Literal["asc", "desc"] = "asc"`; Status sets `"desc"`. | Qt-free (the "Hub Core UI-Free" import-linter contract forbids PySide6 in `hub/core`). |
| Status sort key (`hub/core/columns/basic.py`) | `_status_sort` returns `tuple[int, int, str]`: `(0, 0, "")` no status · `(1, flow, short)` · `(2, 0, short)` no `flow`. | One tuple type for every row (mixing `""` and tuples raises `TypeError`); labels without `flow` sort after those with one. |
| Qt model (`hub/ui/tree_model.py`) | `headerData` answers `Qt.ItemDataRole.InitialSortOrderRole` from `spec.first_order`. | Qt uses this role for the first click on a section; no click handler, persistence unaffected. |
| Qt model (`hub/ui/tree_model.py`) | `_sorted.group_key`: `max` (descending) / `min` (ascending) of the sort keys of the header row and all children. | Same as "first element of `sorted([header, *children], reverse=desc)`". Applies to every column (accepted side effect). Pinned favourites and keyless groups unchanged. |

No new re-sort trigger: `_store_values` already re-sorts when any header or child sort key
of the active column changes. vscodeclaude's launch order (`_get_status_priority`) and the
default (unsorted) priority order are untouched. Descending puts `99` / `99f` (including
kept merged rows) first — accepted and documented.

## `flow` values (gaps of 10)

| `flow` | labels (by prefix) |
|---|---|
| 10, 20, 30, 40 | `01`, `01b`, `02`, `03` |
| 50 | all `03f*` |
| 60, 70, 80 | `04`, `14`, `14i` |
| 90 | all `14f*` |
| 100, 110 | `05`, `06` |
| 120 | all `06f*` |
| 130, 140, 150 | `07`, `17`, `17i` |
| 160 | all `17f*` |
| 170, 180 | `08`, `09` |
| 190 | all `09f*` |
| 200 | `10` |
| 210, 220, 230, 240 | `71`, `72`, `73`, `74` |
| 250, 260, 270, 280 | `81`, `82`, `83`, `84` |
| 290, 300, 310 | `91`, `99`, `99f` |

## Steps (one commit each)

1. `step_1.md` — `flow` in `labels.json` + `_validate_flow` + schema doc.
2. `step_2.md` — `StatusInfo.flow` + workflow-order `_status_sort` + data-model docs.
3. `step_3.md` — `ColumnSpec.first_order` + `InitialSortOrderRole` (first click descending).
4. `step_4.md` — group sort key over header row and children.

## Files

Modified:

- `src/mcp_coder/config/labels.json` — `flow` on every workflow label (step 1)
- `src/mcp_coder/config/label_config.py` — `_validate_flow`, called from `validate_labels_config` (step 1)
- `src/mcp_coder/config/labels_schema.md` — `flow` row (step 1)
- `docs/hub/data-inventory/status-label.md` — `flow` row (step 1)
- `src/mcp_coder/hub/core/labels.py` — `StatusInfo.flow`, `_status_info` (step 2)
- `src/mcp_coder/hub/core/columns/basic.py` — `_status_sort` (step 2); `STATUS_COLUMN.first_order` (step 3)
- `docs/hub/data-model.md` — §4.3 "Fields the hub reads": `flow` row (step 2)
- `src/mcp_coder/hub/core/columns/base.py` — `ColumnSpec.first_order` (step 3)
- `src/mcp_coder/hub/ui/tree_model.py` — `headerData` (step 3); `_sorted.group_key` (step 4)
- `docs/hub/requirements.md` — R-14 (steps 3, 4)
- `docs/hub/open-decisions.md` — D-12 (step 4)
- `tests/hub/core/test_labels.py` (step 2)
- `tests/hub/core/columns/test_basic.py` (step 2, step 3)
- `tests/hub/ui/test_filter_header.py` (step 3)
- `tests/hub/ui/test_tree_model.py` (step 4)

Created:

- `tests/config/test_label_config_flow.py` (step 1)

Unchanged on purpose: `tests/hub/test_fixtures.py` and `tests/hub/catalogue_config.py`
(test catalogues have no `flow`), `workflows/vscodeclaude/issues.py`, `hub/core/assess/priority.py`.
