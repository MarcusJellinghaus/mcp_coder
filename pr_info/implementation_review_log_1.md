# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

src/mcp_coder/hub/ui/tray.py:196 — low — "Close to tray" is added to File after "Exit", so Exit is not the last entry in File. Desktop menus normally end with Exit. Fix: insert the action before Exit, for example with `insertAction` before the first action, plus a separator.
src/mcp_coder/hub/ui/app_identity.py:43 — low — The HRESULT returned by `SetCurrentProcessExplicitAppUserModelID` is never checked, so if that call fails nothing is logged. The docstring says "A failure is logged once", but only registry `OSError`s are caught.

**Decisions**:

tasks

- In src/mcp_coder/hub/ui/tray.py around line 196, insert the "Close to tray" action into the File menu before Exit instead of appending it after, e.g. with `insertAction(<exit action>, close_to_tray_action)` followed by `insertSeparator(<exit action>)`, so Exit stays the last File entry. Update or add a test that checks the File menu order: Close to tray, separator, Exit.
- In src/mcp_coder/hub/ui/app_identity.py around line 43, check the HRESULT returned by `SetCurrentProcessExplicitAppUserModelID`. When it is non-zero (failure), log it once, the same way registry `OSError`s are logged, so the code does what the docstring says. Add a unit test that mocks a failing HRESULT and asserts that the failure is logged.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
