# Step 7 — Repo dialog widgets, chores list, Verify output, `hub_ui_integration` test

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`) only. Write the tests first, then the code. Run pylint, mypy, the fast pytest set and `run_pytest_check(extra_args=["-n", "auto"], markers=["hub_ui_integration"])`, run the formatter, and make exactly one commit.

Precondition: the `hub_ui_integration` run collects and runs `tests/hub/ui/test_repo_dialog.py` (it is not all skipped). If PySide6 or pytest-qt is missing so these tests are skipped, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/ui/repo_dialog.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py` — `UI_ACTIONS["verify_repo"] = show_verify_output`
- `tests/hub/ui/test_repo_dialog.py`:
  - `test_readonly_shown_and_unknown_kind_skipped`: replace `_setting("link", "link")` by a kind with no factory, e.g. `_setting("other", cast(RepoSettingKind, "unregistered"))`;
  - `test_settings_menu_opens_the_repo_dialog` (~line 125): the expected `dialog.widgets` list becomes `show, interactive, bot, auto_merge, github, chores, chore_label, verify_repo, open_repo_session` per repo (registry order = `order`), since the new kinds now have factories;
  - `_no_config_toml`: also patch `repo_extras.get_config_values` (same fake, every key unset) and `repo_extras.load_vscodeclaude_config` (raises `ValueError("workspace_base not configured")`).
- Config isolation of the existing dialog tests: the dialog now calls `verify_repo_disabled` / `open_repo_session_disabled`, which read config through `repo_extras.get_config_values` (`local_path`) and `repo_extras.load_vscodeclaude_config` (`workspace_base`, step 5). Patch both next to the existing `settings_ui.get_config_values` patch in `tests/hub/ui/test_interactive_launch_ui.py`, and add the same patches (an autouse fixture) to `tests/hub/ui/test_launch_bot_ui.py`, which patches no config read today. That fixture also patches `settings_ui.get_config_values` (every key unset), so the link and chores value callbacks (`_github_value`, `_chores_value`) and `auto_merge` never read the developer's config — so no test reads the real config.toml.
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
_text:    shown = [str(value)]; QLineEdit(shown[0]); setEnabled(not disabled); key = setting_key(setting, repo)
          editingFinished -> text = edit.text().strip()
                             if text != shown[0]: _write(engine, key, text); shown[0] = text
          # compares with the value shown in the field (the setting's value callback
          # supplies the default when nothing is saved), not a chores-specific constant:
          # an editingFinished without an edit writes nothing and fires no change callback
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

Patch `settings_ui.get_config_values` (repo_url per repo, no `local_path`), the `repo_extras` config reads (`get_config_values` → no `local_path`; `load_vscodeclaude_config` → a `workspace_base` in `tmp_path`), and `webbrowser.open` in `repo_dialog`.

- **Integration (H1b fixtures, scripted data):** the dialog shows, for each repo, `github`, `chores`, `chore_label`, `verify_repo`, `open_repo_session`; the GitHub label holds the https URL; clicking "Chores (N)" opens a chores dialog listing the scripted chore issues; double-clicking an item calls `webbrowser.open(url)`.
- Show off for a repo → its chores button reads "–" and is disabled.
- Chore label edit + `editingFinished` → `engine.settings.get("repo_extras.a.chore_label") == "housekeeping"`; unchanged text, with nothing saved (field shows the default `chores`) → `editingFinished` writes nothing: `hub.json` has no `repo_extras` key and the change callback is not called.
- Verify button click → `run_action("verify_repo", None, A)` (record via the scripted runner); Open session button → `"open_repo_session"`.
- Link activation and chores click do not call `run_action`.
- `no_launch=True` payload → Open session button disabled, Verify enabled.
- A `disabled` reason (e.g. no workspace_base) → button disabled and its tooltip is the reason.
- `UI_ACTIONS["verify_repo"] is show_verify_output`.
