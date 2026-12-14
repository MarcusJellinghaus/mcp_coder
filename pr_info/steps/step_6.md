# Step 6 — Hub switch: action, tree dialog with Copy as text, delete `hub/core/history.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`) only.
> Write / rewrite the tests first, then the code. Make one commit with tests + code, all checks
> passing. The dialog tests carry the `hub_ui_integration` marker; they need only local Qt
> (offscreen), so run them for this step.

## WHERE

- `src/mcp_coder/hub/core/actions/issue_history.py`: calls the service.
- `src/mcp_coder/hub/ui/history_dialog.py`: `QTreeWidget` dialog.
- Delete `src/mcp_coder/hub/core/history.py`, `tests/hub/core/test_history.py` and
  `tests/hub/core/test_history_load.py`.
- `tests/hub/core/actions/test_issue_history.py`: rewritten.
- `tests/hub/ui/test_history_dialog.py`: rewritten.
- `tach.toml`: module `mcp_coder.hub` gains `{ path = "mcp_coder.services" }` with the comment
  `# Issue timeline (History)`.

## WHAT

`issue_history.py`:

```python
from mcp_coder.services.issue_timeline import load as timeline_load
from ..rate_budget import utc_now

def _history(ctx: ActionContext, row: RowView | None) -> ActionResult:
    if row is None:
        return ActionResult(ok=False, message="issue not listed")
    ref = ctx.registry.by_name(row.repo_name)
    if ref is None:
        return ActionResult(ok=False, message=f"repo {row.repo_name} not configured")
    timeline = timeline_load.load_timeline(
        ref.name, ref.repo_url, ref.executor_job_path, row.key[1],
        ctx.snapshot.paused_until, utc_now())
    return ActionResult(ok=True, payload=timeline)
```

Calling through the module attribute lets tests patch `timeline_load.load_timeline`.

`history_dialog.py`:

```python
class HistoryDialog(QDialog):
    def __init__(self, key: IssueKey, parent: QWidget | None = None) -> None
        # notes: QLabel (PlainText format, grey); tree: QTreeWidget(columnCount=5, header=COLUMNS)
        # buttons: Close + "Copy as text" (ActionRole); tree.itemDoubleClicked -> _open_item
    def set_payload(self, timeline: IssueTimeline) -> None
        # self.text = timeline_text(timeline); notes text; tree.clear(); add table_rows (children)
    def _copy(self) -> None            # QApplication.clipboard().setText(self.text)

def _item(row: TableRow) -> QTreeWidgetItem
        # cells as plain text; tooltip "<qt>" + html.escape(row.tooltip).replace("\n", "<br>")
        # on every column (forces rich text so Qt never interprets the plain text; <br> keeps the
        # line breaks of a multi-line tooltip); url in Qt.UserRole of column 0
def _open_item(item: QTreeWidgetItem, column: int) -> None
        # url = item.data(0, UserRole); if url: QDesktopServices.openUrl(QUrl(url))
def open_history_dialog(...)       # unchanged except: isinstance(payload, IssueTimeline)
```

`__all__ = ["DIALOGS", "HistoryDialog", "open_history_dialog"]` (`history_html` is removed).

## ALGORITHM (`set_payload`)

```
notes = render.notes(timeline)          # the one note builder (step 5); never holds None
self.notes.setText("\n".join(notes)); self.notes.setVisible(bool(notes))
self.tree.clear(); self.tree.addTopLevelItems([_item(r) for r in table_rows(timeline)])
self.text = timeline_text(timeline); resize columns to contents
```

## HOW

- `DIALOGS`, `_forget`, the parent choice, `keep_until_finished`, un-minimize / raise and
  `WA_DeleteOnClose` all stay as they are.
- `history_dialog.py` imports `notes`, `table_rows`, `timeline_text`, `TableRow` and `COLUMNS`
  from `mcp_coder.services.issue_timeline.render` (`render.notes` above stands for that import),
  and `IssueTimeline` from `...timeline`. The dialog builds no note text of its own; the note
  cases are tested once, on `notes`, in step 5.
- Builds stay collapsed under their period (expandable).
- `extensions/__init__.py` keeps mapping `"history": open_history_dialog`.

## Tests (write first)

`test_issue_history.py`:

- Patch `timeline_load.load_timeline`.
- Assert it is called with `("repo", ref.repo_url, ref.executor_job_path, row.key[1],
  PAUSED_UNTIL, <datetime>)`, and that the payload is returned unchanged.
- Both parts failing → still ok.
- No row → not ok, no call.
- Unknown repo section → not ok with `"repo X not configured"`, no call.

`test_history_dialog.py` (rewrite for the tree; keep the existing scenarios):

- Opens non-modal.
- The first top-level item's cells are the Details `status-02:awaiting-planning → status-03:planning`
  and the Who `coordinator`.
- The build child cell reads `implement #7  success`.
- The note label shows the Jenkins note.
- Rerun replaces the content in the same dialog; a minimized dialog is restored.
- Both reasons are shown; empty → "no history".
- Double-clicking a build child opens its console (`opened_urls` fixture).
- **Copy as text** puts `timeline_text(timeline)` on `QApplication.clipboard()`.
- A tooltip containing `<b>x</b>` is shown escaped.
- A multi-line tooltip (`"a\nb"`) is set as `"<qt>a<br>b"`: its lines are separated by `<br>`.
- Rows present, no errors and `jenkins_note=None`: the note label is hidden (no empty label).
- A failed result opens nothing; an ok result without an `IssueTimeline` raises `TypeError`.
- A closed dialog is forgotten; never parent to another history dialog.

Build the fixture timeline with `build_timeline(changes_from_events(...), [BuildEntry(...)], NOW)`,
or construct `IssueTimeline` / `Period` directly.

Before committing, search `src/` and `tests/` for leftover references to `hub.core.history`,
`HistoryPayload`, `history_html` and `entry_text`; none may remain.
