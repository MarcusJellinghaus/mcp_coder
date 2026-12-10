# Step 6 — View → Add favourite… dialog and menu shortcut

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 6** as described in
> `pr_info/steps/step_6.md`. Steps 1–5 are done (`favourite_input.py`, `set_local_favourite`,
> `ui/favourite_dialog.py` with `set_favourite_handler`). Write the tests first, then the code.
> Run mypy, ruff and the tests of the changed modules (unit filter for core tests; marker
> `hub_ui_integration` for `tests/hub/ui/test_favourite_dialog.py` and
> `tests/hub/ui/test_window_chrome.py`). One commit.

## Goal

Menu **View → Add favourite…** (Ctrl+Shift+F) opens a small dialog: one text field (prefilled
from the clipboard when it holds an issue URL) and a repo dropdown of the shown repos (used only
for a bare number; defaults to the selected row's repo, else the first). On OK the key is looked
up in the issue cache (no GitHub request): open → added, the row is selected; closed / unknown →
the message stays in the dialog.

## WHERE

- `src/mcp_coder/hub/core/ui_registry.py` — `MenuEntry.shortcut`, new entry
- `src/mcp_coder/hub/core/actions/favourites.py` — `AddFavouritePayload`, `ADD_FAVOURITE_DIALOG`
- `src/mcp_coder/hub/core/actions/__init__.py` — register `ADD_FAVOURITE_DIALOG`
- `src/mcp_coder/hub/ui/window_chrome.py` — set the shortcut in `_build_menus`
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `AddFavouriteDialog`, `open_add_favourite_dialog`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS["add_favourite_dialog"]`
- Tests: `tests/hub/core/test_ui_registry.py`, `tests/hub/core/actions/test_favourites.py`,
  `tests/hub/ui/test_window_chrome.py`, `tests/hub/ui/test_favourite_dialog.py`

## WHAT

```python
# ui_registry.py
@dataclass(frozen=True)
class MenuEntry:
    menu: str; id: str; label: str; order: int; action_id: str
    shortcut: str | None = None          # Qt key sequence text; #1729 reuses it for F5 / Shift+F5

MenuEntry("View", "add_favourite", "Add favourite…", 30, "add_favourite_dialog",
          shortcut="Ctrl+Shift+F")

# core/actions/favourites.py
@dataclass(frozen=True)
class AddFavouritePayload:
    repos: tuple[RepoRef, ...]           # shown repos, registry order

def _add_favourite_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult
ADD_FAVOURITE_DIALOG = Action(id="add_favourite_dialog", label="Add favourite…", order=60,
                              scope="global", applies=_always, run=_add_favourite_dialog)

# ui/favourite_dialog.py
HIDDEN_MESSAGE = "added — hidden by Show favourites off / a column filter"

class AddFavouriteDialog(QDialog):
    added = Signal(object)               # IssueKey; emitted on a worker thread, queued to the UI thread
    def __init__(self, payload: AddFavouritePayload, window: HubMainWindow,
                 engine: HubEngineLike) -> None
    # attributes for tests: input (QLineEdit), repo_combo (QComboBox), error (QLabel)

def open_add_favourite_dialog(result, key, repo, engine, run_action) -> None   # UiActionHandler
```

## HOW

- `_add_favourite_dialog` returns `ActionResult(ok=True, payload=AddFavouritePayload(repos=...))`
  with `ref for ref in ctx.registry.refs if ctx.settings.get(f"repos.{ref.name}.show")`.
  `_always` is imported from `.menu`.
- `window_chrome._build_menus`: `if entry.shortcut: act.setShortcut(QKeySequence(entry.shortcut))`.
- `open_add_favourite_dialog` (pattern of `open_repo_dialog`): return unless `result.ok`;
  `TypeError` when the payload is not an `AddFavouritePayload`; window =
  `QApplication.activeWindow()` if it is a `HubMainWindow`, else the first `HubMainWindow` in
  `QApplication.topLevelWidgets()`, else return. Import `HubMainWindow` inside the function
  (`extensions` imports this module; a module-level import would close a cycle); use
  `TYPE_CHECKING` for annotations. Show non-modal with `WA_DeleteOnClose`.
- Repo default: `row = window.model.row_view(window.tree.currentIndex())`; select the combo item
  whose `ref.name == row.repo_name`, else index 0.
- Clipboard prefill: `text = QApplication.clipboard().text().strip()`; prefill when it starts
  with `http` and `parse_issue_input` returns a key.
- Lookup source: `window.model.snapshot.issues` at the moment OK is pressed (no GitHub request).
- Thread hop: `engine.set_local_favourite(key, True).add_done_callback(lambda _f: self.added.emit(key))`;
  `added` is connected to `_on_added` with an explicit `Qt.ConnectionType.QueuedConnection`.
  Ordering, which holds for both engines: (1) the engine hands the snapshot holding the new row
  to `on_snapshot`, and the bridge posts its queued `_wake`; (2) only then does the future
  resolve, and `added` posts `_on_added`; (3) the UI thread runs `_wake` first, so
  `snapshot_ready` (connected directly to the window) puts the row into the model; (4) then
  `_on_added` runs and finds the row through `select_issue`. The real engine does (1) before
  (2) inside `_publish`. `FakeEngine.set_local_favourite` (step 2) does the same: it emits the
  next scripted snapshot and only then returns its resolved future. The done callback then runs
  synchronously on the UI thread, which is why the connection must be queued, not auto (auto
  would be a direct call that runs ahead of the posted `_wake`). No change to `UiActionHandler`,
  no bridge access.
  If a test shows the row is still missing from the model when `_on_added` runs, even though the
  fake emitted the snapshot holding the row before returning, write one line to
  `pr_info/.blocked.txt` and stop.
- `_on_added(key)`: `if not window.select_issue(key): window.footer.show_message(HIDDEN_MESSAGE, 10_000)`;
  then `self.accept()`. The OK button is disabled while waiting, so the dialog stays alive until then.

## ALGORITHM

```text
_on_ok():
  parsed = parse_issue_input(input.text(), payload.repos, repo_combo.currentData())
  if isinstance(parsed, str): error.setText(parsed); return
  snapshot = window.model.snapshot; msg = lookup_message(parsed, snapshot.issues if snapshot else {})
  if msg: error.setText(msg); return
  ok_button.setEnabled(False); engine.set_local_favourite(parsed, True).add_done_callback(emit added(parsed))
```

## DATA

- Messages shown in `error`: the parser's errors, `#123 is closed — not added`,
  `#123 not found in <owner/repo>`.
- Footer on a hidden result: `added — hidden by Show favourites off / a column filter` (10 s).

## Tests (write first)

`tests/hub/core/test_ui_registry.py`: `test_menu_entries_registered` pin gets the View entry;
its `shortcut == "Ctrl+Shift+F"`; other entries have `shortcut is None`.
(`tests/hub/core/actions/test_refresh.py` checks every menu `action_id` is in `ACTIONS`.)

`tests/hub/core/actions/test_favourites.py`: `_add_favourite_dialog` payload lists shown repos only.

`tests/hub/ui/test_window_chrome.py`: the View menu action "Add favourite…" has shortcut Ctrl+Shift+F.

`tests/hub/ui/test_favourite_dialog.py` (`hub_ui_integration`, `FakeEngine`, `make_hub_window`):
- repo combo lists the payload repos; defaults to the selected row's repo, else the first.
- clipboard with an issue URL → prefilled; with other text → empty.
- open issue in `window.model.snapshot.issues`, with a `FakeEngine` scripted with a next
  snapshot that holds the row in Favourites: pressing OK → `local_favourites_set == [(key, True)]`,
  and the fake emits that snapshot before returning. Then (`qtbot.waitUntil`) the row is
  selected (`window.tree.currentIndex()` maps to `key`), the dialog is closed, and the footer
  does not show `HIDDEN_MESSAGE`, because the row is visible.
- `select_issue` returns `False` → footer message `HIDDEN_MESSAGE`.
- closed issue / unknown issue / PR URL → message in `error`, `set_local_favourite` not called.
- failed result or wrong payload: no dialog / `TypeError`.
