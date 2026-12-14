# Step 3 — `TreeExpansion`: expanded by default, collapses remembered

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`:
create `hub/ui/expansion.py` (`TreeExpansion`, `prune_collapsed`), wire it
into `HubMainWindow`, remove `favourites.py` and its extension entry, and move
its tests to `tests/hub/ui/test_expansion.py`. Tests first. One commit.
Steps 1 and 2 (`HubTreeModel.expansion_key` / `parent_nodes`,
`persistence.COLLAPSED_KEY` / `load_collapsed`) are already in place.

## WHERE
- `src/mcp_coder/hub/ui/expansion.py` (new)
- `src/mcp_coder/hub/ui/main_window.py` — `__init__`, `save_table`, `reset_layout`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — drop `favourites` import and
  `UiExtension("favourites", …)`
- delete `src/mcp_coder/hub/ui/favourites.py`
- move `tests/hub/ui/test_favourites.py` → `tests/hub/ui/test_expansion.py`
  (`move_file`), then adapt

## WHAT
```python
def prune_collapsed(keys: Set[GroupKey], snapshot: HubSnapshot) -> set[GroupKey]:
    """Return ``keys`` without entries of closed or missing issues in trusted repos."""

class TreeExpansion:
    """Expands every parent node except those the user collapsed; remembers those."""

    def __init__(self, tree: QTreeView, model: HubTreeModel, saved: Any,
                 on_change: Callable[[], None]) -> None: ...
    collapsed: set[GroupKey]
    def clear(self) -> None: ...
    def _on_layout(self, *_args: Any) -> None: ...
    def _on_toggle(self, index: QModelIndex, *, collapsed: bool) -> None: ...
```

## HOW
- `TreeExpansion.__init__`: `self.collapsed = load_collapsed(saved)`;
  connect `model.layoutChanged` → `_on_layout`;
  `tree.expanded` → `partial(self._on_toggle, collapsed=False)`;
  `tree.collapsed` → `partial(self._on_toggle, collapsed=True)`.
  Keep `# pylint: disable-next=no-member  # inherited Qt signal` where the
  codebase does.
- `HubMainWindow.__init__`, right after `self._setup_tree()` (before
  `apply_default_layout()`):
  `self.expansion = TreeExpansion(self.tree, self.model, engine.settings.get(persistence.COLLAPSED_KEY), self._schedule_save)`
- `save_table`: also
  `collapsed = [list(key) for key in sorted(self.expansion.collapsed)]` and
  `settings.update(persistence.COLLAPSED_KEY, lambda _old: collapsed, notify=False)`.
- `reset_layout`: add `persistence.COLLAPSED_KEY` to the keys set to `None`,
  and call `self.expansion.clear()` **before** `self.apply_default_layout()`
  (its `model.sort(-1)` emits the `layoutChanged` that expands everything).
  Update its docstring.
- No guard flag: re-application expands only keys not in the set, so the
  `expanded` handler changes nothing for them (module docstring says so).

## ALGORITHM
```
prune_collapsed: names = {row.key[0]: row.repo_name for row in snapshot.scope_rows}
    keep key unless: name = names.get(key[0]); state = snapshot.repos.get(name)
        trusted = state is not None and state.last_fetched and not state.error
        issue = snapshot.issues.get(key)
        drop = trusted and (issue is None or issue["state"] != "open")
_on_layout: if model.snapshot: kept = prune_collapsed(...); if kept != collapsed: collapsed = kept; on_change()
    for key, index in model.parent_nodes(): if key not in collapsed and not tree.isExpanded(index): tree.expand(index)
_on_toggle: key = model.expansion_key(index); if key is None: return
    before = len(collapsed); add (collapsed) / discard (expanded); if len changed: on_change()
```

## DATA
- `collapsed: set[GroupKey]`; saved as sorted `list[list[str | int]]`.
- Sentinel keys never match a `full_name` in `scope_rows`, so they are never pruned.

## Tests (write first) — `tests/hub/ui/test_expansion.py`
Keep the moved helpers (`_row`, `_plain`, `_with_favourites`, `_with_label_group`, `_window`). Change:
- Invert `test_favourites_group_is_expanded_again_when_it_reappears` and
  `test_label_group_is_expanded_again_when_it_reappears` → collapsed group
  stays collapsed after it disappears and reappears. Delete
  `test_favourites_extension_is_registered`; add one asserting `"favourites"`
  is no longer in `extensions.UI_EXTENSIONS`.
- Fresh start (no saved state): every parent is expanded — top-level
  row-headed group, nested sub-epic, inner label-only node, PR group.
- Collapse a sub-epic → `window.save_table()` → `hub.json` `collapsed` holds
  its key → new `FakeEngine` on the same settings path + new window + same
  snapshot → that node collapsed, all others expanded.
- A later snapshot (refresh) and a sort (`window.model.sort(col)`) keep the collapse.
  The refresh snapshot must change the structure (e.g. add a row, as
  `test_user_collapse_is_respected_on_later_snapshots` does): a refresh without
  a structural change emits no `layoutChanged`, so the test would pass whatever
  the code does.
- A new epic in a later snapshot appears expanded.
- Expanding a collapsed node removes its key; save scheduled
  (`window._save_timer.isActive()`).
- Top-level group whose group key changes but header stays
  (`LinkIndex(headers=…)`) keeps its collapse.
- Reset layout (View → Reset layout or `window.reset_layout()`) → set empty,
  saved key `None`, every parent expanded.
- `prune_collapsed` unit tests: closed issue dropped; missing issue dropped;
  open issue kept; repo without scope rows kept; repo not fetched / with error
  kept; `FAVOURITES_KEY`, `PR_GROUP_KEY`, `("label:bug", 0)` kept.
  Use `RepoState(last_fetched=NOW)` keyed by the row's `repo_name`.
- Window-level prune: saved collapsed key of a closed issue is gone after the
  first snapshot's `layoutChanged`.
