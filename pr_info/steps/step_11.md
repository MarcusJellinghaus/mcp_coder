# Step 11 — `hub_ui_integration` test: Jenkins column and `open_console`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_11.md` only. This step adds one UI test; fix production code only if the test exposes a bug in this PR's modules. Run pylint, mypy, lint-imports, the fast unit tests (`-n auto`), this test file with `markers=["hub_ui_integration"]`, and the full `hub_ui_integration` suite (`extra_args=["-n", "auto"], markers=["hub_ui_integration"]`, no path) via the MCP tools until all pass, format, and make one commit. The full suite catches regressions of steps 6, 7 and 10 (new column, row action, footer segments) in existing UI tests such as `tests/hub/ui/test_main_window.py` and `tests/hub/ui/test_scale.py`; fix those tests or this PR's modules in this step.

## WHERE

- New: `tests/hub/ui/test_jenkins_column.py`

## WHAT

```python
pytestmark = pytest.mark.hub_ui_integration
def test_jenkins_column_renders_and_opens_console(hub_window, ...) -> None: ...
```

## HOW

- H1b fixtures: `make_hub_window` / `hub_window` (`tests/hub/ui/conftest.py`), `FakeEngine`, `FakeActionRunner`, `make_row`, `make_snapshot` (`tests/hub/conftest.py`); pattern: `tests/hub/ui/test_window_actions.py` (`pytest.importorskip("pytestqt")`, `ORDERED_COLUMNS`, `COL`).
- Scripted snapshot: one row whose `cells` carry a running `JenkinsCell` (`number=412`, url `http://jenkins/job/A/412/`).

## ALGORITHM

```
deliver the snapshot to the window
assert the Jenkins column's display text is "#412 · <n> min" and the tooltip contains "step:"
menu = window.row_menu(index of the row) -> contains an entry "Open Jenkins console"
double-click the Jenkins cell -> FakeActionRunner records ("open_console", row key, None)
```

## DATA

Assertions on the model's display / tooltip roles, the context-menu action texts and the runner's calls. No browser is opened (the fake runner never runs the action).
