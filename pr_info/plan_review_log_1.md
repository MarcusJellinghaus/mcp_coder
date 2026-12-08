# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_8.md:26` — high — `OPEN_SESSION._open_applies` (`hub/core/actions/sessions.py`) returns True for any non-`None` `open_mode`. Step 8 adds `"show"` to `OpenMode` and only deletes the `"workspace"` branch, so Open session still applies on active rows: the right-click menu lists both Show session and Open session. `_open_run`'s final `else` branch then calls `_open_intervention` for `"show"` and starts an intervention session, even under `--no-launch`, because `"show"` is exempt from the `--no-launch` block. The plan must restrict `_open_applies` (and `_open_run`) to `launch` / `intervention` / `reopen` and add a test that Open session does not apply in `"show"` mode.

`pr_info/steps/step_9.md:35` — medium — The `"reopen"` condition "known single live session" does not match the other steps when a `.to_be_deleted` sibling exists. Step 7 (`step_7.md:15,23`) builds the text and refusal from the sole live part but leaves `SessionCell.folder` / `git` unchanged; today they are `None` whenever any sibling is `.to_be_deleted`. Step 8 (`step_8.md:26`) excludes such siblings for `"show"`. If reopen applies with a sibling present, `_open_run` reads `cell.folder` = `None` and the confirm text shows `Git: None`. The plan must pick one rule: either block show/reopen when a `.to_be_deleted` sibling exists, or fill `folder` / `git` from the sole live part. It should then test the 1 live + 1 `.to_be_deleted` case.

`pr_info/steps/step_16.md:33` — medium — `apply_default_layout` "window shown maximised" also runs at startup, during construction (`step_16.md:34`). `hub/ui/app.py:109-113` deliberately keeps the window hidden for `--minimized` with a tray, and showing or maximising it inside the constructor breaks that. The issue only asks that the window fit the screen's available geometry. The plan should set the geometry or window state without calling `show`, and add a test that constructing the window with nothing saved leaves it hidden.

`pr_info/steps/step_6.md:32` — low — The dependency refusal text is "on hold: blocked by an open issue", but the issue's example is "on hold: blocked by #N". `IssueState.dependency_blocked` is a bool and carries no blocker number. The plan should either accept the generic text explicitly or have the Session cell build the refusal from the row's `BlockerHold` refs.

**Decisions**:

tasks

- In pr_info/steps/step_8.md, restrict OPEN_SESSION._open_applies and _open_run (hub/core/actions/sessions.py) to open_mode in {"launch", "intervention", "reopen"}. With that change, Open session does not apply in "show" mode, and "show" can never reach _open_intervention, including under --no-launch. Add a planned test that Open session does not apply, and does not start an intervention, when open_mode is "show".
- In pr_info/steps/step_7.md and step_9.md, use one rule for a row with one live session and one .to_be_deleted sibling: fill SessionCell.folder and SessionCell.git from the single live part, the same part that already supplies the text and the refusal. Reopen and show then work with valid folder and git values. Make the "known single live session" condition in step_9.md match this rule. Add a planned test for 1 live + 1 .to_be_deleted that checks folder and git are set and the reopen confirm text does not contain 'Git: None'.
- In pr_info/steps/step_16.md, change apply_default_layout so that it only sets the geometry or window state to fit the screen's available geometry. It must never call show() or showMaximized(), because it also runs during construction and the --minimized tray path in hub/ui/app.py needs the window to stay hidden. Add a planned test that a window constructed with no saved layout is not visible.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_7.md:20` — high — The Session column gets `double_click=(OPEN_SESSION.id,)`, and step 8 (`step_8.md:22`) changes it to `(SHOW_SESSION.id, OPEN_SESSION.id)`. `OPEN_SESSION` still applies in `"launch"` and `"intervention"` modes (`step_8.md:27`), and `_open_mode` returns those modes for rows without a session. So a double-click on an empty Session cell starts a new session or an intervention. Issue §5 says "empty → nothing". The Session double-click must run Open session only in `"reopen"` mode, for example through a separate reopen action id, plus a test that a double-click on an empty Session cell sends nothing.
`pr_info/steps/summary.md:30` — medium — The column order keeps PR 45 and Jenkins 45 (`step_1.md:14`: "the rest unchanged"). The issue comment (user decision after approval) requires PR before Jenkins and says "give them distinct `order` values". Step 1 needs distinct orders, for example PR 44 and Jenkins 45 or Jenkins 46, plus a test that the order is Repo, Issue, Title, Status, PR, Jenkins, Session, Next Action.
`pr_info/steps/step_9.md:56` — medium — The dirty-path notice "opened as is (uncommitted changes) — session files not updated" is only the message of an `ok=True` `ActionResult`. `HubMainWindow._action_done` shows only failures, and `_open_confirm` (`step_9.md:47`) has one text for every reopen, so the user never sees the notice the issue requires. Either add it to the confirm text when `cell.git == "Dirty"`, or show the success message, and add a test for it.
`pr_info/steps/step_16.md:43` — medium — `fit_title` (and `set_zoom` in `step_17.md:43`) calls `header.blockSignals(True)` around `setColumnWidth`. That also blocks the connection from `QHeaderView.sectionResized` to `QTreeView.columnResized`, which repaints the column and updates the horizontal scroll range, so cells and the scroll bar can fall out of sync with the header (analytical). Use a guard flag that the save handler checks, or have the handler ignore the Title section, instead of blocking signals. Add a test that the horizontal scroll range follows the new widths.

**Decisions**:

tasks

- In pr_info/steps/step_7.md and step_8.md, change the Session column's double_click so that Open session can only run in "reopen" mode. Add a separate reopen action id that applies only when open_mode == "reopen", and use it in double_click as (SHOW_SESSION.id, <reopen id>) in place of OPEN_SESSION.id. This way a double-click on an empty Session cell never starts a launch or an intervention, as issue §5 requires ("empty → nothing"). Add a planned test that a double-click on an empty Session cell sends no action.
- In pr_info/steps/step_1.md and summary.md, give PR and Jenkins distinct `order` values with PR before Jenkins, for example PR 44 and Jenkins 45. Add a planned test that the column order is Repo, Issue, Title, Status, PR, Jenkins, Session, Next Action.
- In pr_info/steps/step_9.md, make sure the user sees the dirty-path notice. When cell.git == "Dirty", add "opened as is (uncommitted changes) — session files not updated" to the _open_confirm text, so it is not only in a success ActionResult message that is never shown. Add a planned test that the reopen confirm text contains the notice for a Dirty cell and does not contain it for a Clean cell.
- In pr_info/steps/step_16.md (fit_title) and step_17.md (set_zoom), remove header.blockSignals(True/False) around setColumnWidth. Use an instance guard flag instead: set it during programmatic resizes and have the width-save handler return early while it is set. Blocking signals also stops QTreeView's own columnResized repaint and scroll-range update. Add a planned test that the horizontal scroll bar's maximum changes after fit_title or set_zoom changes the column widths.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
