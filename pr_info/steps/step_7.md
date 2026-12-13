# Step 7 — Chart handler, `DIALOGS` reuse, snapshot refresh and registration

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only. It uses
`chart_payload` (step 3), the action id `dependency_chart` (step 4) and `ChartDialog` (step 6). Model the
handler and registry on `src/mcp_coder/hub/ui/history_dialog.py`. Write the tests first. One commit.

## WHERE

- `src/mcp_coder/hub/ui/chart_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py`
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

```python
DIALOGS: list[ChartDialog] = []
"""Open dependency charts; tests clear it."""

class ChartDialog(QDialog):
    def on_snapshot(self, snapshot: HubSnapshot, catalogue: LabelCatalogue) -> None: ...

def open_dependency_chart(
    result: ActionResult, key: IssueKey | None, repo: RepoName | None,
    engine: HubEngineLike, run_action: RunAction,
) -> None: ...   # UI_ACTIONS handler

def _on_snapshot(catalogue: LabelCatalogue, snapshot: HubSnapshot) -> None: ...

def install(window: HubMainWindow, bridge: QtSnapshotBridge, app: QApplication,
            engine: HubEngineLike) -> None: ...   # UiExtension
```

## HOW

- **Refresh** (`on_snapshot`): skip when `closed`;
  `new = chart_payload(snapshot, (payload.anchor, *payload.members), catalogue)`. Step 3's rule: the
  first open anchor decides. `None` (no anchor open, or the first open anchor's group has fewer than
  two ranked nodes) → `closed = True`, show the note, keep the last chart; `new != payload` →
  `set_payload(new)`. Never calls `run_action` (every action's finish publishes a snapshot: it would
  loop).
- **Handler** `open_dependency_chart`: not ok or no key → return; payload not a `ChartPayload` →
  `TypeError`. Reuse the first dialog in `DIALOGS` whose `payload.members` contains `key` (first
  `closed = False`, then `set_payload(payload)`, so the notes are rebuilt without the "group no longer
  open" note), else create one: parent `QApplication.activeWindow()`, but never another
  `ChartDialog` (use its `parentWidget()`); append to `DIALOGS`; remove on `finished` / `destroyed`;
  `keep_until_finished(dialog)` without a parent. Then un-minimise, `show`, `raise_`, `activateWindow`.
- **Extension** `install`: `bridge.snapshot_ready.connect(partial(_on_snapshot, load_label_catalogue()))`
  — the catalogue is loaded once and bound, no module-level state. `_on_snapshot(catalogue, snapshot)`
  calls `on_snapshot(snapshot, catalogue)` on every dialog in `list(DIALOGS)`.
- **Registration** in `extensions/__init__.py`: `"dependency_chart": open_dependency_chart` in
  `UI_ACTIONS`; `UiExtension("dependency_chart", chart_dialog.install)` in `UI_EXTENSIONS`.

## ALGORITHM (on_snapshot)

```
if self.closed: return
new = chart_payload(snapshot, (self.payload.anchor, *self.payload.members), catalogue)
if new is None: self.closed = True; refresh notes; return
if new != self.payload: self.set_payload(new)
```

## DATA

`DIALOGS: list[ChartDialog]`; dialog state = `payload` + `closed`.

## Tests (write first)

Autouse fixture clears `DIALOGS` before and closes / clears after (like `test_history_dialog.py`).
Payloads built with `chart_payload` over a small chained group; `_on_snapshot` called directly with a
catalogue from `make_catalogue()` (no `install` needed).

- handler with an ok result opens one non-modal dialog; a second call for another member of the same
  group reuses it (`len(DIALOGS) == 1`); a failed result opens nothing; a wrong payload type raises.
- reuse of a closed dialog (made `closed` by `_on_snapshot`): a new ok result for one of its members
  sets `closed is False` and the label text no longer contains "group no longer open — not updating".
- right-click menu on a chained issue row shows "Dependency chart" (via `window.row_menu`, with a
  `FakeActionRunner` result) and opens the dialog.
- `_on_snapshot` with a changed group updates `payload`; an identical snapshot leaves the payload object
  unchanged; anchor closed → follows the next member; no chartable group left → `closed` and the note
  in the label text, later snapshots ignored.
- `_on_snapshot` with the anchor still open but its group dropped below two ranked nodes (its blocker
  link removed), while another former member's group stays chartable → `closed`, the note shown, the
  last payload kept.
- `extensions.UI_ACTIONS["dependency_chart"] is open_dependency_chart` and `"dependency_chart"` in the
  `UI_EXTENSIONS` ids.
