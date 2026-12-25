# Step 4 — Toolbar button "New session ▾"

Issue #1937, section 3. See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_4.md`. Implement step 4
> only: a toolbar button "New session" with a menu of the shown repos; picking one runs the
> existing `open_repo_session` action. Write the tests first, then the implementation.
> No file or network access on the UI thread. Finish with one commit containing tests and
> implementation, with all checks passing.

## WHERE

- `src/mcp_coder/hub/ui/window_chrome.py` — build the button in `_build_toolbar`, fill the
  menu, update its enabled state
- `src/mcp_coder/hub/ui/main_window.py` — create the menu attribute in `__init__` (next to
  `columns_menu`); call `update_new_session(snapshot)` in `_on_snapshot`
- Tests: `tests/hub/ui/test_window_chrome.py`

## WHAT

```python
NEW_SESSION_TEXT = "New session"
"""Text of the toolbar button; the ▾ is the menu indicator Qt draws for a button with a menu."""

NEW_SESSION_NO_LAUNCH_TIP = "New session: disabled (--no-launch)"

class WindowChrome(WindowActions):
    new_session_button: QPushButton
    new_session_menu: QMenu

    def _build_new_session_button(self) -> None: ...
    def _fill_new_session_menu(self) -> None: ...
    def update_new_session(self, snapshot: HubSnapshot) -> None: ...
```

Add `NEW_SESSION_TEXT` to `__all__`.

## HOW

- `_build_toolbar` calls `_build_new_session_button()` after the toggle groups and before
  the spacer, so the refresh button stays last with the spacer before it.
- The button: `QPushButton(NEW_SESSION_TEXT)`, `setMenu(self.new_session_menu)`,
  `setFocusPolicy(NoFocus)`, disabled until a snapshot arrives; preceded by a separator.
- `new_session_menu.aboutToShow.connect(self._fill_new_session_menu)` (as `columns_menu`).
- `_fill_new_session_menu` reads only `self.model.snapshot` (no file access). Each entry's
  `triggered` calls `self.run_action("open_repo_session", None, repo)`; use the action
  group / bound-method pattern of the file, since PySide6 does not pass `checked` to a
  `partial` slot (store the repo with `setData` and connect `menu.triggered`).
- The action itself returns the reason when the repo has no folder; the menu checks nothing.

## ALGORITHM

```
_fill_new_session_menu:
    menu.clear(); snapshot = self.model.snapshot
    for repo in (snapshot.repos if snapshot else {}): act = menu.addAction(repo); act.setData(repo)
update_new_session(snapshot):
    enabled = not self._options.no_launch and bool(snapshot.repos)
    if button.isEnabled() != enabled: button.setEnabled(enabled)
    tip = NEW_SESSION_NO_LAUNCH_TIP if no_launch else "Open a session without an issue in a shown repo"
```

## DATA

Menu entries: one per key of `HubSnapshot.repos` (the shown repos), in that order; entry
data = the `RepoName`.

## TESTS

- `test_window_chrome.py` (marker `hub_ui_integration`):
  - the button exists in the toolbar, text `NEW_SESSION_TEXT`, has a menu, sits before the
    spacer; `test_refresh_button_sits_at_the_right_end_of_the_toolbar` keeps passing
  - disabled before the first snapshot and after a snapshot without repos; enabled after a
    snapshot with shown repos
  - disabled with `--no-launch` even with shown repos, tooltip `NEW_SESSION_NO_LAUNCH_TIP`
  - emitting `aboutToShow` fills one entry per shown repo, in snapshot order; a second
    snapshot with other repos changes the entries on the next `aboutToShow`
  - triggering an entry calls `run_action("open_repo_session", None, <repo>)` (replace the
    window's `run_action` with a recorder)
- Slow / integration tests: `hub_ui_integration` — `tests/hub/ui/test_window_chrome.py`.
