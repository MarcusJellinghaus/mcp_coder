# Step 10 — Footer widget with three zones

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_10.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- New `src/mcp_coder/hub/ui/footer.py`
- `src/mcp_coder/hub/ui/main_window.py`
- Tests: new `tests/hub/ui/test_footer.py`; update `tests/hub/ui/test_main_window.py` (`_footer_labels`), `test_merge_ui.py` and `test_window_actions.py` (`statusBar().currentMessage()`), check `test_filter_header.py` still finds the labels via `statusBar().findChildren(QLabel)`

## WHAT
```python
class FooterBar(QWidget):
    labels: dict[str, QLabel]          # by FooterItem.id
    message: QLabel                    # failed-action / refusal slot, hidden when empty
    def __init__(self, parent: QWidget | None = None) -> None
    def update_items(self, items: Sequence[FooterItem]) -> None
    def show_message(self, text: str, timeout_ms: int = 10_000) -> None
```
- `HubMainWindow.footer: FooterBar`; `_render_footer` → `self.footer.update_items(items)`; `_show_message` → `self.footer.show_message(text)`. Remove `_footer_labels`.

## HOW
- Layout: `QHBoxLayout` → left zone layout (message first), stretch, centre zone layout, stretch, right zone layout.
- Added once with `statusBar().addPermanentWidget(footer, 1)`; `showMessage` is no longer used.
- Labels are created on first sight of an id and updated in place (text, tooltip, stylesheet only when changed); ids missing from the snapshot are hidden, not deleted.
- Message: red text (`color: #c00000`), shown in the left zone; while it shows, the `last_fetch` label is hidden. A single-shot `QTimer` (restarted per message) clears it.
- Attention background per label as today (`ATTENTION_COLOURS`).

## ALGORITHM
```
seen = set()
for pos_by_zone, item in items:              # items already in segment order
    label = labels.get(item.id) or create in zone layout
    place label at its index within the zone (insertWidget if indexOf differs)
    update text / tooltip / style if changed; label.setVisible(not (item.id == "last_fetch" and message shown))
    seen.add(item.id)
hide labels whose id not in seen
```

## DATA
Zones from `FooterItem.zone` (step 4).

## Tests
- Items land in their zone in order; a second snapshot updates the same `QLabel` objects (identity check); a missing id hides its label.
- `show_message`: red, `last_fetch` hidden, both restored after the timeout (short timeout in the test).
- Failed action and Session refusal both appear in `footer.message`.

## Commit
`feat(hub): three-zone footer updated in place`
