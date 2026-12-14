# Step 8 — History context menu on build rows; hub docs

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: extend `tests/hub/ui/test_history_dialog.py` first, then wire the context
menu in `src/mcp_coder/hub/ui/history_dialog.py`. Double-click keeps opening
the row's URL. Then update the hub docs. Run the checks, then commit once.

## WHERE

- `src/mcp_coder/hub/ui/history_dialog.py`
- `tests/hub/ui/test_history_dialog.py`
- Docs: `docs/hub/requirements.md` (R-52), `docs/hub/data-model.md` (§4.13),
  `docs/hub/architecture.md` (`services/issue_timeline` row),
  `docs/hub/data-inventory/jenkins.md`

## WHAT

```python
_BUILD_ROLE = Qt.ItemDataRole.UserRole + 1   # (job_path, number) of a build row

class HistoryDialog(QDialog):
    def __init__(self, key: IssueKey, engine: HubEngineLike, parent: QWidget | None = None) -> None: ...
    def build_menu(self, item: QTreeWidgetItem | None) -> QMenu | None: ...   # None for non-build rows
```

## HOW

- `open_history_dialog` no longer drops `engine`: it passes it to `HistoryDialog`.
- `open_history_dialog` parent guard: the active window is read when the
  History result arrives, after the load, so a Build timeline dialog may be
  active then. Extend the existing guard to
  `if isinstance(parent, (HistoryDialog, BuildTimelineDialog)): parent = parent.parentWidget()`
  — both delete themselves on close (`WA_DeleteOnClose`) and would destroy
  History with them; it also keeps parent chains from growing. Update the
  guard's comment.
- `_item` stores `row.build` in `_BUILD_ROLE` of column 0 when set (read it
  back as `job_path, number = item.data(0, _BUILD_ROLE)`; Qt may return a list).
- `tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)`;
  `customContextMenuRequested` → `menu = self.build_menu(self.tree.itemAt(pos))`;
  when set, `menu.exec(self.tree.viewport().mapToGlobal(pos))`.
- `build_menu` entries:
  - "Build timeline…" → `open_build_timeline_dialog((job_path, number), self._engine, self.parentWidget())`
  - "Open console" → `_open_item(item, 0)` (the row's URL)
- `itemDoubleClicked` stays connected to `_open_item`.
- Update the module docstring: context menu on build rows.

## ALGORITHM

```
build_menu(item):
    build = item.data(0, _BUILD_ROLE) if item else None
    if not build: return None
    menu = QMenu(self); add "Build timeline…" and "Open console" actions; return menu
```

## DATA

No new data; `_BUILD_ROLE` holds `(job_path, number)`.

## Docs

- R-52: build rows have a context menu (Build timeline…, Open console); the
  Build timeline dialog shows one build's phases (start, duration, status,
  nesting, self-time), pipeline time and time "outside phases" (rows from 20 s,
  total counts all), loaded on click from the archived `mcp_coder_*.jsonl`
  logs, else the console, naming the source; notices for no phase lines and
  for a running build.
- §4.13: `load_build_phases(job_path, number, now) -> BuildPhases` in
  `services/issue_timeline/build_phases.py`, model fields, source order,
  console time correction, error rules, `HubEngine.load_build_phases` on the
  long action pool; parser in `jenkins_operations/phase_timeline.py`.
- `architecture.md`: add `build_phases.py` to the `services/issue_timeline` row.
- `data-inventory/jenkins.md`: one row for the build timeline requests
  (`get_build`, `get_build_artifacts`, `download_artifact` per jsonl, console
  via the log cache on fallback).

## Tests (`hub_ui_integration`)

Add an autouse fixture next to the existing `fixture_clear_dialogs` in
`tests/hub/ui/test_history_dialog.py` that closes every dialog in
`build_timeline_dialog.BUILD_DIALOGS` and clears it before and after each test
(the existing fixture only clears `history_dialog.DIALOGS`), so the Build
timeline dialogs these tests open don't carry over into later tests.

- `build_menu` on a build child row has "Build timeline…" and "Open console";
  on a period row it is `None`.
- triggering "Build timeline…" opens a dialog in `BUILD_DIALOGS` for
  `(job_path, number)` and calls the engine; its parent is not the History dialog.
- triggering "Open console" opens the console URL (`opened_urls` fixture).
- double-click on a build row still opens its console (existing test stays green).
- closing the History dialog leaves the Build timeline dialog open.
- a History result arriving while a Build timeline dialog is the active window
  (patch `QApplication.activeWindow` to return it): the History dialog's
  parent is not that dialog (it is the dialog's `parentWidget()`), and the
  History dialog survives closing the Build timeline dialog (still in
  `DIALOGS`, not destroyed).
