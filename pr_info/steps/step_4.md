# Step 4 — `hub_ui_integration` test: double-click on Issue and Status

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only. Steps 1–3 are done. Add one test to `tests/hub/ui/test_window_actions.py` and reuse its helpers. No production code changes. Run the checks listed in the summary plus the `hub_ui_integration` marker run; all must pass. Then make one commit.

## Precondition

PySide6 and pytest-qt must be installed: the test must run, not be skipped. If `run_pytest_check(extra_args=["-n", "auto", "-rs", "tests/hub/ui/test_window_actions.py"], markers=["hub_ui_integration"])` reports the module skipped (missing `pytestqt` or `PySide6.QtWidgets`), write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify: `tests/hub/ui/test_window_actions.py`, in the `# ---- double-click` section.

## WHAT

```python
def test_double_click_issue_and_status_run_open_and_refresh_issue(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None: ...
```

## HOW

- `_window(qtbot, make_hub_window, monkeypatch, tmp_path, core_actions.ACTIONS)`: the real registry. Keep the default columns: `COLUMNS` now carries the ids from step 3, and `COL` maps a column id to its index.
- `FakeActionRunner` records the calls; no engine and no network.

## ALGORITHM

```
window = _window(..., core_actions.ACTIONS)
window.tree.doubleClicked.emit(window.model.index(0, COL["issue"]))
window.tree.doubleClicked.emit(window.model.index(0, COL["status"]))
assert window.engine.runner.calls == [("open_issue", KEY, None), ("refresh_issue", KEY, None)]
```

## DATA

`FakeActionRunner.calls: list[tuple[str, IssueKey | None, RepoName | None]]`.

## Commit

`test(hub): double-click on Issue and Status cells runs F7 actions`
