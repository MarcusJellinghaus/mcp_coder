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
