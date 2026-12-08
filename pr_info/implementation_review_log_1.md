# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/core/history.py:299` — low — `_jenkins_part` catches every Jenkins error and shows it only in the dialog, without logging it. `get_builds_overview` has no `@log_function_call`, and its comment says "the caller logs", so a Jenkins failure here never reaches `hub.log` or the log dock. Errors from `create_jenkins_client` are not logged either. The GitHub part does get an ERROR line through `@log_function_call`. Add a `logger.warning(...)` in the except branch.

`src/mcp_coder/hub/ui/history_dialog.py:118` — low — When History runs again for an issue whose dialog is minimized, `show()`, `raise_()` and `activateWindow()` do not restore the dialog, so nothing visible happens. This misses the acceptance criterion that a second run raises the open dialog with the new content. Clear `WindowMinimized` from `windowState()`, or call `showNormal()` when the dialog is minimized.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/history.py around line 299 (_jenkins_part), add a logger.warning(...) in the except branch that catches Jenkins errors. Include the exception and cover failures from both create_jenkins_client and get_builds_overview, so a Jenkins failure reaches hub.log and the log dock and is no longer shown only in the dialog. Add or extend a unit test that asserts the warning is logged when the Jenkins client raises.
- In src/mcp_coder/hub/ui/history_dialog.py around line 118, when History runs again for an issue whose dialog is already open, restore the dialog if it is minimized. Call showNormal(), or clear Qt.WindowMinimized from windowState(), before raise_() and activateWindow(), so a second run shows the open dialog with the new content. Add a test that minimizes the dialog, triggers History again, and asserts the dialog is no longer minimized.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/ui/history_dialog.py:109` — low — A new dialog's parent is `QApplication.activeWindow()`. The fetch takes a few seconds, and if another issue's history dialog has focus while it runs, that dialog becomes the parent. All history dialogs have `WA_DeleteOnClose`, so closing the parent also destroys the new dialog without warning. Fix: when the active window is a `HistoryDialog`, use its parent instead (or `keep_until_finished`).

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/history_dialog.py around line 109, stop a new history dialog from being parented to another HistoryDialog. If QApplication.activeWindow() is a HistoryDialog, use that dialog's parent (the main hub window) instead, so closing one history dialog (WA_DeleteOnClose) no longer destroys another. Add a test where a HistoryDialog is the active window when a second dialog is created. Assert that the second dialog's parent is not the first dialog, and that it stays open after the first is closed.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
