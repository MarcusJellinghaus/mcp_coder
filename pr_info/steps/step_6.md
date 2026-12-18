# Step 6 — Footer click plumbing

## LLM prompt
Read `pr_info/steps/summary.md` (section "Hub", footer click plumbing) and this file.
Implement step 6 only: footer items can carry an action id, and a click on such a label
runs that action through the window. Generic plumbing, no new segment yet. Tests first.
One commit.

## WHERE
- `src/mcp_coder/hub/core/model.py` — `FooterItem`
- `src/mcp_coder/hub/core/footer/base.py` — `FooterSegment`
- `src/mcp_coder/hub/core/publish.py` — `_with_footer`
- `src/mcp_coder/hub/ui/footer.py` — clickable label, `FooterBar.action_clicked`
- `src/mcp_coder/hub/ui/main_window.py` — connect `footer.action_clicked`
- Tests: `tests/hub/core/footer/test_basic.py` (or the publish tests) for the copy,
  `tests/hub/ui/test_footer.py`, `tests/hub/ui/test_main_window.py`

## WHAT
```python
# model.py — added last, with a default (positional FooterItem calls keep working)
class FooterItem: ...; action: str | None = None
# footer/base.py — added last, with a default
class FooterSegment: ...; action: str | None = None
# publish._with_footer
dataclasses.replace(item, id=segment.id, zone=segment.zone, action=segment.action)

# ui/footer.py
class _FooterLabel(QLabel):
    clicked = Signal(str)
    action: str | None              # set by FooterBar.update_items
    def mousePressEvent(self, event: QMouseEvent) -> None
class FooterBar(QWidget):
    action_clicked = Signal(str)

# ui/main_window.py
def _on_footer_action(self, action_id: str) -> None: self.run_action(action_id, None, None)
```

## HOW
- `FooterBar.update_items` creates every item label as `_FooterLabel` (one class, no
  separate path), connects `label.clicked` to `self.action_clicked` once at creation,
  and on every update sets `label.action = item.action` and the cursor
  (`Qt.PointingHandCursor` with an action, default cursor otherwise).
- `HubMainWindow.__init__`: `self.footer.action_clicked.connect(self._on_footer_action)`
  (bound method, not a lambda).

## ALGORITHM
```
mousePressEvent(event):
    if self.action and event.button() == Qt.LeftButton: self.clicked.emit(self.action)
    super().mousePressEvent(event)
```

## DATA
`FooterItem.action` / `FooterSegment.action`: registered action id or `None`
(display-only, as all existing segments).

## Tests (write first)
- `_with_footer` copies `action` from the segment (both `build_snapshot` and
  `footer_snapshot` go through it).
- `test_segment_zone_defaults_to_left` still builds `FooterItem` positionally.
- Click on a label whose item has an action emits `action_clicked(action_id)`; a label
  without an action emits nothing.
- Main window: a footer click runs the action on the engine (`FakeEngine` records it).
