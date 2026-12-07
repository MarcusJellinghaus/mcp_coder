# Step 9 — `hub_ui_integration` test: repo dialog entries and session row actions

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` only.
> Write the test (no production code is expected). Run the checks listed in the
> summary, plus
> `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/hub/ui"], markers=["hub_ui_integration"])`
> (the whole hub UI suite, so the real toggle, settings, contributor, footer and
> action registries added in steps 1-8 are checked against the existing hub UI
> tests). All must pass. Produce one commit for this step.

## Precondition

The `hub_ui_integration` run needs PySide6 and pytest-qt. If the marker run
reports the new test as skipped because Qt is missing, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `tests/hub/ui/test_interactive_launch_ui.py`

## WHAT

```python
pytestmark = pytest.mark.hub_ui_integration
pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

def test_repo_dialog_shows_launch_interactive_and_auto_merge(...) -> None
def test_row_menu_offers_open_and_delete_session(...) -> None
```

## HOW

- Reuse H1b fixtures: `make_hub_window` (`tests/hub/ui/conftest.py`), and
  `FakeEngine`, `FakeActionRunner`, `make_snapshot`, `make_row` from
  `tests/hub/conftest.py`. Follow `tests/hub/ui/test_repo_dialog.py` for opening
  the dialog through Settings → Repos… with a scripted `ReposPayload`, and
  `tests/hub/ui/test_window_actions.py` for `window.row_menu(index)`.
- Dialog test:
  - monkeypatch `settings_ui.get_config_values` to return `True` for
    `auto_merge`;
  - open the dialog for repos `("a",)`;
  - assert `dialog.widgets[("a", "interactive")]` is a `QCheckBox`, and
    `dialog.widgets[("a", "auto_merge")]` is a `QLabel` with text `"on"`.
- Context menu test:
  - Scripted snapshot with two rows. One has a cell
    `SessionCell(open_mode="workspace", can_delete=False, …)`. The other has
    `SessionCell(open_mode=None, can_delete=True, folder=…, git="Clean", …)`.
  - Publish it through the fake engine; build `row_menu` for each row.
  - Assert that the menu entry labels are `"Open session"` for the first and
    `"Force-delete session folder"` for the second.
  - The real `ACTIONS` registry is used (no monkeypatch of `ACTIONS`).

## ALGORITHM

```
engine = FakeEngine([make_snapshot(rows=[row_open, row_delete])], settings_path=tmp_path / "hub.json")
window = make_hub_window(engine); engine.emit_next(); qtbot.waitUntil(lambda: window.model.snapshot is not None)
for row, label in ((row_open, "Open session"), (row_delete, "Force-delete session folder")):
    menu = window.row_menu(window.model.index_of(row.key))
    assert label in [a.text() for a in menu.actions()]
```

## DATA

None (test only).
