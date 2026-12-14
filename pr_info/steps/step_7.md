# Step 7 — Build timeline dialog

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: `tests/hub/ui/test_build_timeline_dialog.py` first (marked
`hub_ui_integration`, using `FakeEngine.build_phases_result`), then the dialog
module. Follow `src/mcp_coder/hub/ui/history_dialog.py` for registry, parenting
and raise logic, and `favourite_dialog.AddFavouriteDialog.added` for the queued
signal. Run the checks, then commit once.

## WHERE

- New: `src/mcp_coder/hub/ui/build_timeline_dialog.py`
- New: `tests/hub/ui/test_build_timeline_dialog.py`

## WHAT

```python
BuildKey = tuple[str, int]   # (job_path, number)
BUILD_DIALOGS: dict[BuildKey, BuildTimelineDialog] = {}

class BuildTimelineDialog(QDialog):
    loaded = Signal(object)   # the finished Future, delivered queued on the UI thread

    def __init__(self, build: BuildKey, engine: HubEngineLike, parent: QWidget | None = None) -> None: ...
    def load(self) -> None: ...                       # show "loading…", start the engine load
    def set_phases(self, phases: BuildPhases) -> None: ...

def open_build_timeline_dialog(
    build: BuildKey, engine: HubEngineLike, parent: QWidget | None
) -> BuildTimelineDialog: ...
```

## HOW

- Title `"Build timeline — <job_path> #<number>"`; non-modal;
  `WA_DeleteOnClose`; a grey word-wrapped notes `QLabel` (plain text); a
  `QTreeWidget` with `COLUMNS` from `build_phases`, `setRootIsDecorated(False)`
  (flat list, indentation comes from the What cell); buttons Copy as text and Close.
- `self.loaded.connect(self._on_loaded, Qt.ConnectionType.QueuedConnection)`.
- Copy as text puts `build_phases_text(phases)` on the clipboard.
- Parent: the caller passes the History dialog's parent, never the History
  dialog (its `WA_DeleteOnClose` would destroy this one); with `parent is None`
  call `keep_until_finished(dialog)`.

## ALGORITHM

```
load():   notes = "loading…"; clear tree; self._pending = engine.load_build_phases(*build)
          self._pending.add_done_callback(self._done)
_done(f): with suppress(RuntimeError): self.loaded.emit(f)        # dialog may be closed/deleted
_on_loaded(f): if f is not self._pending: return                  # an older load
               exc = f.exception(); if exc: notes = str(exc); return
               self.set_phases(f.result())
set_phases: notes = "\n".join(header_lines(phases)); one item per row with row_cells; text = build_phases_text
open_build_timeline_dialog: reuse BUILD_DIALOGS[build] or create (forget on finished/destroyed);
          dialog.load(); un-minimize; show(); raise_(); activateWindow(); return dialog
```

## DATA

`BUILD_DIALOGS` keyed by `(job_path, number)`; `self.text` holds the Copy-as-text string.

## Tests (`hub_ui_integration`)

Autouse fixture `_clear_build_dialogs` (as `fixture_clear_dialogs` in
`tests/hub/ui/test_history_dialog.py`): close every dialog in
`build_timeline_dialog.BUILD_DIALOGS` and clear it before and after each test,
so no open dialog carries over into a later test.

- a scripted `BuildPhases` with rows → one tree item per row, notes show the
  source line; `engine.build_phases_calls == [(job, number)]`.
- no rows + `NO_PHASES_NOTICE` → the notice in the notes, no items.
- `phases_error` → the reason in the notes.
- an exception on the future → its message in the notes.
- pending future → notes read "loading…".
- opening the same build again reuses the dialog and loads again (two calls).
- Copy as text puts `build_phases_text(...)` on the clipboard.
- a closed dialog is removed from `BUILD_DIALOGS`.
