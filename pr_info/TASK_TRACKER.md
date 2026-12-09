# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Move the action path into `WindowActions` (`window_actions.py`) — [step_1.md](./steps/step_1.md)

- [x] Implementation: create `window_actions.py` with `WindowActions(QMainWindow)` and move `_MESSAGE_TIMEOUT_MS` plus the 12 action-path methods unchanged; `HubMainWindow(WindowActions)`; fix imports
- [x] Quality checks: format, mypy, ruff, pytest (`hub_ui_integration`, `tests/hub/ui`) — fix all issues
- [x] Commit message prepared

### Step 2: Move toolbar, menus and Help → Legend into `WindowChrome` (`window_chrome.py`) — [step_2.md](./steps/step_2.md)

- [ ] Implementation: create `window_chrome.py` with `WindowChrome(WindowActions)` and move `_FILTERS_PREFIX`, `_toggle_checked` and the 8 chrome methods unchanged; `HubMainWindow(WindowChrome)`; fix imports
- [ ] Quality checks: format, mypy, ruff, pytest (`hub_ui_integration`, `tests/hub/ui`), final verification (file size ≤ 650, no test lost, compact diff, full unit suite, pylint, vulture, lint-imports, tach) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: compact diff `main...HEAD` shows only moved blocks, import lines and the allowed edits from the summary
- [ ] PR summary prepared
