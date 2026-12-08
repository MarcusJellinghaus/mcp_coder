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
