# Step 10 — Tray notifications: start-up gate, coalesced message, click target

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_10.md`).
Implement step 10 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests) until all pass. This
step is exactly one commit.

## WHERE
- `src/mcp_coder/hub/ui/tray.py` (extend `HubTray`)
- Tests: `tests/hub/ui/test_tray.py`

## WHAT
```python
TITLE_MAX = 64     # Windows balloon title
TEXT_MAX = 256     # Windows balloon text

class HubTray(QObject):
    # new state
    _prev: HubSnapshot | None
    _first_taken_at: datetime | None
    _gate_open: bool
    _target: IssueKey | None
    def on_snapshot(self, snapshot: HubSnapshot) -> None: ...   # + notifications
    def _notify(self, title: str, lines: list[str], target: IssueKey | None) -> None: ...
    def _on_message_clicked(self) -> None: ...
```
`icon.messageClicked.connect(self._on_message_clicked)` (with a tray only).

## HOW
- Runs on every delivered snapshot, before the window's own slot; the extension
  keeps its own previous snapshot (`window.model` still holds the old one).
- `_notify` always logs one `logger.info` line per entry of `lines`. The summary
  passes `[title]` as `lines` (a balloon with empty text may not show on
  Windows). With a tray it also calls
  `icon.showMessage(clip(title, TITLE_MAX), clip("\n".join(lines), TEXT_MAX))`
  once and remembers `target`. Without a tray: log only (N-06).
- Click: `window.show_and_raise()`; then `window.select_issue(target)` when a
  target is set. A row hidden by filters → `select_issue` returns False → the
  window is only raised.

## ALGORITHM
```
on_snapshot(s):
    update icon / tooltip (step 9)
    if _first_taken_at is None: _first_taken_at = s.taken_at
    if not _gate_open:
        if gate_open(s, _first_taken_at):
            _gate_open = True; n = attention_count(s)
            if n: _notify(summary, [summary], None)   # summary only, no per-row
    elif _prev is not None:
        notes = diff(_prev, s)
        if notes: _notify("mcp-coder hub", [format_notification(x) for x in notes], notes[0].issue)
    _prev = s
```
Titles: summary `"1 issue needs attention"` / `"N issues need attention"` (also
the log line); per publish `"mcp-coder hub"` with one `format_notification`
line per row as text.

## DATA
- `FakeTray.messages`: list of `(title, text)`.
- Log lines: one per notification (`format_notification`), one for the summary.

## Tests (write first)
`test_tray.py` (`hub_ui_integration`, `fake_tray`, `FakeEngine` with a scripted
snapshot sequence + `emit_next()`; sources via `SourceState`):
- gate closed (a source without `last_ok` / `last_error`): a row rising to red →
  no message, no log line.
- gate opens on a snapshot with 2 red rows → exactly one summary message
  `"2 issues need attention"` + log line; no per-row message for that snapshot.
- gate opens with 0 red rows → no message.
- gate opens through the 10-minute cap (`taken_at` 10 min after the first) with a
  source never run.
- after the gate: two rows rise in one snapshot → one message with two lines;
  next snapshot unchanged → no new message; dark red → red → none.
- click target: `messageClicked.emit()` → window visible and
  `window.tree.currentIndex()` is `window.model.index_of(first key)`.
- notified row filtered out (in `scope_rows`, not in `rows` / `groups`) → click
  only shows the window; current index unchanged.
- summary click → window shown, no selection.
- no tray (default fixture): same rising row → log line only (`caplog`).
- view switch: a snapshot with a different `view_mode` and rows only partly
  overlapping → no notification for keys not in both.
