# Summary — #1854 hub: readable tree

Wider, zoom-scaled indentation, drawn ▸/▾ triangles, every parent node expanded
by default, and the set of nodes the user collapsed remembered in `hub.json`.

The tree decoration stays in the Title column (`setTreePosition`). The issue's
Decisions 1–13 apply throughout; this plan follows them, with one simplification
noted below.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| Expansion logic | `hub/ui/favourites.py`, a `UiExtension` that expands pinned groups once per appearance, in-memory only | `hub/ui/expansion.py`: `TreeExpansion`, a window-owned object holding the **collapsed** set; every other parent node is expanded on each model `layoutChanged`. `favourites.py` and its extension entry are removed. |
| Persistence | `table`, `zoom` (in `save_table`), `window` (in `save_state`) | adds top-level `collapsed` (`persistence.COLLAPSED_KEY`): sorted list of `[repo, number]` pairs, written by `save_table` (debounced via `_schedule_save`, `notify=False`), cleared by `reset_layout` |
| Persistence key of a node | — | `HubTreeModel.expansion_key(index)`: top-level → `snapshot.links.headers.get(key)` else `key`; inner → `key`; `None` for nodes without children. `HubTreeModel.parent_nodes()` yields `(key, index)` for every node with children. |
| Stale entries | — | `prune_collapsed(keys, snapshot)`: drops an issue key only when its repo has scope rows, is fetched and error-free, and the issue is closed or missing. Sentinel keys never match a repo, so they are kept. Runs on `layoutChanged`. |
| Indentation | fixed `_INDENT = 11` | `_INDENT = 16` at zoom 1.0; `_apply_zoom` sets `round(16 × zoom)` |
| Branch arrows | Fusion's fixed 4×8 px `PE_IndicatorBranch` | `hub/ui/branch_style.py`: `BranchArrowStyle(QProxyStyle("Fusion"))` set on the tree; a filled polygon sized from the font, clamped to the slot, palette Text / HighlightedText; leaves draw nothing |

### Simplifications (KISS)

- **No guard flag** during re-application (deviation from the issue's
  Constraints wording, not its behaviour): the walk only expands nodes whose
  key is *not* in the set, so the `expanded` handler's `discard` is a no-op for
  them. Handlers call the save callback only when the set really changed.
- `TreeExpansion` takes `(tree, model, saved_value, on_change)` — it loads
  itself, needs no hook in `_restore_state` and no access to window internals.
  Its interface is the `collapsed` attribute plus `clear()`.
- One loader `persistence.load_collapsed(value)`; writing is a one-liner in
  `save_table`.
- `select_issue` needs no code: `scrollTo` expands ancestors, which is a real,
  visible expansion and is persisted like an arrow click.

### Behaviour changes worth knowing

- "Pull requests without issue" now starts expanded (Decision 5).
- A collapsed pinned / label group stays collapsed after it disappears and
  comes back (Decision 2): two tests in the old `test_favourites.py` invert.
- Reverses #1818 Decision 12 ("new inner nodes start collapsed … nothing
  persists").

## Files

### Created
- `src/mcp_coder/hub/ui/expansion.py` — `TreeExpansion`, `prune_collapsed`
- `src/mcp_coder/hub/ui/branch_style.py` — `BranchArrowStyle`, `triangle`
- `tests/hub/ui/test_tree_model_expansion.py`
- `tests/hub/ui/test_persistence_collapsed.py`
- `tests/hub/ui/test_branch_style.py`
- `tests/hub/ui/test_expansion.py` — moved from `tests/hub/ui/test_favourites.py`

### Modified
- `src/mcp_coder/hub/ui/tree_model.py` — `expansion_key`, `parent_nodes`
- `src/mcp_coder/hub/ui/persistence.py` — `COLLAPSED_KEY`, `load_collapsed`
- `src/mcp_coder/hub/ui/main_window.py` — `TreeExpansion` wiring, `save_table`,
  `reset_layout`, zoom-scaled indent, `BranchArrowStyle` install
- `src/mcp_coder/hub/ui/extensions/__init__.py` — drop the `favourites` entry
- `tests/hub/ui/test_window_actions.py` — `indentation() == 16`
- `tests/hub/ui/test_zoom.py` — indentation follows the zoom
- `docs/hub/data-model.md` (§4.12), `docs/hub/data-inventory/hub-memory-and-settings.md`,
  `docs/hub/requirements.md` (R-10)

### Deleted
- `src/mcp_coder/hub/ui/favourites.py`
- `tests/hub/ui/test_favourites.py` (moved, see above)

## Steps

1. `HubTreeModel.expansion_key` / `parent_nodes`
2. `persistence.COLLAPSED_KEY` / `load_collapsed`
3. `TreeExpansion` + `prune_collapsed`, window wiring, `favourites.py` removed
4. Zoom-scaled indentation
5. `BranchArrowStyle` triangles
6. Docs
