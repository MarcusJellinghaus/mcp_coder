# Step 6 — Expand the Favourites group once per run

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`).
Implement step 6 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests and
`run_lint_imports_check`) until all pass. This step is exactly one commit.

## WHERE
- New `src/mcp_coder/hub/ui/favourites.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py` (registration)
- Tests: new `tests/hub/ui/test_favourites_group.py`

## WHAT
```python
def install(
    window: HubMainWindow,
    bridge: QtSnapshotBridge,
    app: QApplication,
    engine: HubEngineLike,
) -> None:
    """Expand the Favourites group the first time it appears in this run."""
```
`extensions/__init__.py`: `from .. import favourites` and
`UI_EXTENSIONS: list[UiExtension] = [UiExtension("favourites", favourites.install)]`.
`favourites.py` must not import `extensions` (avoid a cycle);
`HubMainWindow`, `QtSnapshotBridge` only under `TYPE_CHECKING`.

## HOW
Connect to `window.model.layoutChanged` (emitted at the end of every
`apply_snapshot` and every sort, after the rows are in place). Once the group has
been expanded, the handler does nothing for the rest of the run, so a later user
collapse is respected.

## ALGORITHM
```
done = False
def on_layout(*_args):
    if done: return
    index = window.model.index_of(FAVOURITES_KEY)
    if index.isValid(): window.tree.expand(index); done = True
window.model.layoutChanged.connect(on_layout)
```

## DATA
None (view state only).

## Tests (write first)
`test_favourites_group.py` (`hub_ui_integration`; `make_hub_window` with a
`FakeEngine` and scripted snapshots, `engine.emit_next()` + `qtbot.waitUntil`):
- first snapshot without Favourites, second with it → group expanded
  (`window.tree.isExpanded(index)`).
- user collapses it (`window.tree.collapse(index)`), next snapshot still has the
  group → stays collapsed.
- extension is registered: `"favourites"` in `[e.id for e in extensions.UI_EXTENSIONS]`.
