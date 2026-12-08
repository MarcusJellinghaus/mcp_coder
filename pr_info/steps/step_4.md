# Step 4 — History dialog, `UI_ACTIONS` handler, `hub_ui_integration` test

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_4.md`) only. Steps 1–3 are done: `HISTORY` is in
`ACTIONS` and returns `ActionResult(ok=True, payload=HistoryPayload)`. TDD:
write `tests/hub/ui/test_history_dialog.py` first, then the dialog module and
the registration. Run pylint, the fast pytest set (`-n auto`), mypy,
lint-imports, and pytest with `markers=["hub_ui_integration"]` for
`tests/hub/ui/test_history_dialog.py` and `tests/hub/ui/test_desktop.py`; all
must pass. Format the code and make exactly one commit.

## WHERE

- Create `src/mcp_coder/hub/ui/history_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py`: import
  `open_history_dialog`, add `"history": open_history_dialog` to `UI_ACTIONS`.
- Create `tests/hub/ui/test_history_dialog.py`
- Move the `opened_urls` fixture from `tests/hub/ui/test_desktop.py` to
  `tests/hub/ui/conftest.py` (unchanged body; Qt imported inside the fixture).

## HOW

- Module never imports `extensions` (it is imported by it), like
  `repo_dialog.py` / `text_dialog.py`.
- Imports: `html`, `functools.partial`; `PySide6.QtCore` (`Qt`, `QUrl`),
  `PySide6.QtGui.QDesktopServices`, `PySide6.QtWidgets` (`QApplication`,
  `QDialog`, `QDialogButtonBox`, `QTextBrowser`, `QVBoxLayout`, `QWidget`);
  `..core.history` (`BuildEntry`, `HistoryPayload`, `console_url`,
  `entry_text`); `..core.model` (`IssueKey`, `RepoName`);
  `..core.results.ActionResult`; `.base` (`HubEngineLike`, `RunAction`);
  `.keep_alive.keep_until_finished`.
- Link click: `browser.setOpenLinks(False)`; `browser.anchorClicked` →
  `QDesktopServices.openUrl(url)` called from Python (so `opened_urls`
  intercepts it).

## WHAT

```python
DIALOGS: dict[IssueKey, HistoryDialog] = {}
"""Open history dialogs by issue; tests clear it."""

class HistoryDialog(QDialog):
    def __init__(self, key: IssueKey, parent: QWidget | None = None) -> None: ...
        # title f"History — {key[0]}#{key[1]}", non-modal, WA_DeleteOnClose,
        # self.browser = QTextBrowser, Close button box, resize(800, 600)
    def set_payload(self, payload: HistoryPayload) -> None: ...

def history_html(payload: HistoryPayload) -> str: ...
def open_history_dialog(result: ActionResult, key: IssueKey | None,
                        repo: RepoName | None, engine: HubEngineLike,
                        run_action: RunAction) -> None: ...
def _forget(key: IssueKey, dialog: HistoryDialog, *_args: object) -> None: ...
def _open_link(url: QUrl) -> None: ...
```

## ALGORITHM

```
history_html:   (every text passes html.escape)
  github line: grey "GitHub: {github_error}" when set
  jenkins line: grey "Jenkins: {jenkins_error}" when set, else "{jenkins_note}" in small grey
  one <div> per entry: entry_text(e); BuildEntry adds ' <a href="{console_url(build)}">console</a>'
  no entries and no errors → "no history"

open_history_dialog:
  if not result.ok or key is None: return                       # status bar already told
  if not isinstance(result.payload, HistoryPayload): raise TypeError(...)
  dialog = DIALOGS.get(key)
  if dialog is None:
      parent = QApplication.activeWindow(); dialog = HistoryDialog(key, parent); DIALOGS[key] = dialog
      dialog.finished / dialog.destroyed → partial(_forget, key, dialog); if parent is None: keep_until_finished(dialog)
  dialog.set_payload(result.payload); dialog.show(); dialog.raise_(); dialog.activateWindow()

_forget: if DIALOGS.get(key) is dialog: del DIALOGS[key]
```

## DATA

`set_payload` = `self.browser.setHtml(history_html(payload))`. One dialog per
`IssueKey` in `DIALOGS`.

## Tests (`tests/hub/ui/test_history_dialog.py`)

Header like `test_desktop.py`: `pytestmark = pytest.mark.hub_ui_integration`,
`pytest.importorskip("pytestqt")`, `pytest.importorskip("PySide6.QtWidgets")`;
Qt / `hub.ui` imports inside the tests. Autouse fixture clears
`history_dialog.DIALOGS` before and after each test.

- **Integration (H1b fixtures)**: `FakeEngine([make_snapshot(rows=[row])],
  FakeActionRunner({"history": ActionResult(ok=True, payload=p1)}), …)`,
  `make_hub_window(engine)`, `engine.emit_next()`, wait for the row; trigger
  the "History" entry of `window.row_menu(window.model.index(0, 0))`;
  `qtbot.waitUntil(lambda: KEY in DIALOGS)`; dialog not modal; plain text
  contains a status line, a build line and the Jenkins note; runner calls
  `[("history", KEY, None)]`.
- **Run again**: set `engine.runner.results["history"]` to a payload with a
  `github_error`; trigger again; `waitUntil` the new text appears; same
  dialog object (`is`), `len(DIALOGS) == 1`.
- **Both parts failing**: `open_history_dialog(ActionResult(ok=True,
  payload=HistoryPayload((), "gh reason", "jk reason", None)), KEY, None,
  engine, run)`; the dialog's plain text contains `"GitHub: gh reason"` and
  `"Jenkins: jk reason"` and does not contain `"no history"`.
- **Console link**: `dialog.browser.anchorClicked.emit(QUrl(url))` →
  `opened_urls == [QUrl(url)]` (uses the moved `opened_urls` fixture).
- **ok=False**: call `open_history_dialog(ActionResult(ok=False, message="x"),
  KEY, None, engine, run)` → `DIALOGS` stays empty.
- **Closed dialog is forgotten**: `dialog.close()` → `waitUntil(lambda: KEY
  not in DIALOGS)`.
