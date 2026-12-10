# Step 2 — Optional Copy button in `show_text_dialog`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
> TDD: add the tests to `tests/hub/ui/test_text_dialog.py` first, then change `src/mcp_coder/hub/ui/text_dialog.py`.
> Run the checks listed at the end; all must pass. One commit for the step.

## WHERE

- Modified: `src/mcp_coder/hub/ui/text_dialog.py`
- Modified: `tests/hub/ui/test_text_dialog.py` (module already marked `hub_ui_integration`)

## WHAT

```python
def show_text_dialog(
    title: str, text: str, parent: QWidget | None = None, *, copy: bool = False
) -> QDialog: ...
```

Docstring: add one sentence — with ``copy`` a Copy button puts ``text`` on the clipboard; the dialog stays open.

## HOW

- After the `QDialogButtonBox(Close)` is built:
  `button = buttons.addButton("Copy", QDialogButtonBox.ButtonRole.ActionRole)` and connect `button.clicked` to a lambda calling `QApplication.clipboard().setText(text)` (same call as `log_view.py`).
- `QApplication` is already imported in the module. An `ActionRole` button does not close the dialog.
- Existing callers (`show_verify_output`) are unchanged → no Copy button there.

## ALGORITHM

```
build dialog as today
if copy:
    copy_button = buttons.addButton("Copy", ActionRole)
    copy_button.clicked.connect(lambda: QApplication.clipboard().setText(text))
```

## DATA

Unchanged return: the shown `QDialog`.

## Tests

- `test_copy_button_puts_text_on_clipboard`: `show_text_dialog("T", "a\nb", copy=True)`; find the `QPushButton` with text `Copy` (`dialog.findChildren(QPushButton)`); `click()`; `QApplication.clipboard().text() == "a\nb"`; dialog still visible.
- `test_no_copy_button_by_default`: `show_text_dialog("T", "x")` has no `QPushButton` with text `Copy`.
- `qtbot.addWidget(dialog)` in both, as the existing tests do.

## Checks

- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_text_dialog.py"])`
- `run_mypy_check`, `run_ruff_check`
- `run_format_code` before the commit.

Commit message: `feat(hub): optional Copy button in the text dialog`
