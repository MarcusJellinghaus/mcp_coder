# Step 7 — `hub_ui_integration` test: Merge inline button and confirmation

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`
> exactly. Test only — no production code change expected. Run format, pylint,
> mypy, and pytest with `markers=["hub_ui_integration"]` on the new file plus
> the fast marker set (`-n auto`); commit once when all pass. If the test needs
> a production change to pass, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `tests/hub/ui/test_merge_ui.py`

## WHAT

```python
pytestmark = pytest.mark.hub_ui_integration
def test_merge_is_the_rows_inline_action(...) -> None
@pytest.mark.parametrize(("answer", "sent"), [("No", False), ("Yes", True)])
def test_merge_click_asks_and_runs_only_on_yes(...) -> None
```

## HOW

Follow `tests/hub/ui/test_window_actions.py`: `pytest.importorskip("pytestqt")`,
`pytest.importorskip("PySide6.QtWidgets")`, the `make_hub_window` fixture,
`FakeEngine([snapshot], FakeActionRunner(...), settings_path=tmp_path / "hub.json")`,
`engine.emit_next()`, `qtbot.waitUntil(...)`, and the `_patch_question`
pattern (monkeypatched `QMessageBox.question`). Use the real `MERGE` and
`core_actions.ACTIONS` (no monkeypatched action list).

Scripted snapshot: one row built as in step 5's test helper (status
`status-10:pr-created`, `PR_CELL` merge-ready with `number=7`,
`base_branch="main"`, `SessionCell(no_launch=False)`).

## ALGORITHM

```
window = build window over the scripted snapshot
assert tree_model.inline_action(ACTIONS, row, snapshot).id == "merge"
patch QMessageBox.question → answer
window._delegate.inline_clicked.emit("merge", KEY)
assert asked == ["Squash-merge PR #7 into main?"]
assert runner.calls == ([("merge", KEY, None)] if sent else [])
```

## DATA

`FakeActionRunner` result for `"merge"`: `ActionResult(ok=False, message="PR changed — not merged")`;
in the Yes case also assert the status bar shows that message.
