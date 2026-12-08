# Step 7 — Repo dialog widgets, chores list, Verify output, `hub_ui_integration` test

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only. Write the tests first, then the code. Run pylint, mypy, the fast pytest set and `run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])`, run the formatter, and make exactly one commit.

Precondition: the `hub_ui_integration` run collects and runs `tests/hub/ui/test_repo_dialog.py` (it is not all skipped). If PySide6 or pytest-qt is missing so these tests are skipped, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/ui/repo_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS["verify_repo"] = show_verify_output`
- `tests/hub/ui/test_repo_dialog.py` — `test_readonly_shown_and_unknown_kind_skipped`: replace `_setting("link", "link")` by a kind with no factory, e.g. `_setting("other", cast(RepoSettingKind, "unregistered"))`
- New `tests/hub/ui/test_repo_extras_ui.py` (`pytestmark = pytest.mark.hub_ui_integration`, reuse the `open_dialog` / `_payload` patterns of `test_repo_dialog.py`)

## WHAT

```python
_LAUNCH_BUTTONS = frozenset({"open_repo_session"})

def _write(engine: HubEngineLike, key: str, value: Any) -> None   # widened from bool
def _link(setting, repo, value, engine, run_action, disabled) -> QWidget
def _button(setting, repo, value, engine, run_action, disabled) -> QWidget
def _text(setting, repo, value, engine, run_action, disabled) -> QWidget
def _chores(setting, repo, value, engine, run_action, disabled) -> QWidget
def show_chores_dialog(repo: RepoName, chores: Sequence[ChoreIssue], parent: QWidget | None) -> QDialog

WIDGET_KINDS = {"toggle": _toggle, "readonly": _readonly, "link": _link,
                "button": _button, "text": _text, "chores": _chores}
```

## ALGORITHM

```
_link:    value falsy -> QLabel("–"); else QLabel(f'<a href="{value}">{value}</a>'), linkActivated.connect(webbrowser.open)
_button:  QPushButton(setting.label); setEnabled(not disabled); clicked -> run_action(setting.id, None, repo)
_text:    QLineEdit(str(value)); setEnabled(not disabled); key = setting_key(setting, repo)
          editingFinished -> text = edit.text().strip(); if text != engine.settings.get(key): _write(engine, key, text)
_chores:  isinstance(value, str) -> disabled QPushButton(value)
          else QPushButton(f"Chores ({len(value)})"); clicked -> show_chores_dialog(repo, value, button.window())
show_chores_dialog: non-modal QDialog "Chores – <repo>", WA_DeleteOnClose; QListWidget, one item per issue
          "#<n>  <title>  [<status>]" with url in Qt.UserRole; itemDoubleClicked -> webbrowser.open(url);
          Close button; keep_until_finished(dialog) when parent is None; show(); return dialog
RepoDialog: disabled = reason is not None or (payload.no_launch and ((key is not None and locked_by_no_launch(key))
                       or (setting.kind == "button" and setting.id in _LAUNCH_BUTTONS)))
```

Link and chores never call `run_action`, so they work while Verify / a clone runs for the same repo. Module docstring of `repo_dialog.py`: mention the chores list dialog.

## DATA

Widgets in `dialog.widgets[(repo, setting_id)]`: `QLabel` (link), `QPushButton` (button, chores), `QLineEdit` (text).

## Tests (write first)

Patch `settings_ui.get_config_values` (repo_url per repo, no `local_path`), the `repo_extras` resolver's config read (a `workspace_base` in `tmp_path`), and `webbrowser.open` in `repo_dialog`.

- **Integration (H1b fixtures, scripted data):** the dialog shows, for each repo, `github`, `chores`, `chore_label`, `verify_repo`, `open_repo_session`; the GitHub label holds the https URL; clicking "Chores (N)" opens a chores dialog listing the scripted chore issues; double-clicking an item calls `webbrowser.open(url)`.
- Show off for a repo → its chores button reads "–" and is disabled.
- Chore label edit + `editingFinished` → `engine.settings.get("repo_extras.a.chore_label") == "housekeeping"`; unchanged text → no write (change callback not called).
- Verify button click → `run_action("verify_repo", None, A)` (record via the scripted runner); Open session button → `"open_repo_session"`.
- Link activation and chores click do not call `run_action`.
- `no_launch=True` payload → Open session button disabled, Verify enabled.
- A `disabled` reason (e.g. no workspace_base) → button disabled and its tooltip is the reason.
- `UI_ACTIONS["verify_repo"] is show_verify_output`.
