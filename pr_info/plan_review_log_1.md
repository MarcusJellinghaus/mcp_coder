# review-plan review log 1

## Round 1 — 2026-12-18

**Findings**:

- `pr_info/steps/step_4.md:52` — medium — The TDD list only tests zoom on the Legend and text dialogs. Label groups, Star an issue…, Chores, History and Build timeline get no test, and the History / Build timeline column refit after a zoom change (`_fit_columns`, issue Changes §1) is not tested at all. The issue's acceptance criterion "every listed dialog follows the zoom" can't be checked, and a missed `follow_zoom` call would go unnoticed. Add one parametrized test that opens each of these dialogs at zoom 1.5 and checks the font, plus a check that History refits its columns after `announce(...)`.
- `pr_info/steps/step_3.md:57` — low — UI test 6 checks that the red status's row "contains `\"red\"`". The text `\"dark red\"` also contains `\"red\"`, so a wrong colour mapping would still pass. Assert on the whole row-colour cell instead, e.g. `>red</td>`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (TDD list around line 52), add one parametrized test that opens each zoom-following dialog not yet covered (Label groups, Star an issue…, Chores, History, Build timeline) at zoom 1.5 and asserts its font follows the zoom. Also add a test that History (and Build timeline, if it uses `_fit_columns`) refits its columns after `announce(...)` changes the zoom.
- In pr_info/steps/step_3.md (UI test 6, around line 57), make the red status row assertion match the whole row-colour cell (e.g. `>red</td>`) instead of a substring that `"dark red"` also matches.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-18

**Findings**:

`pr_info/steps/step_4.md:48` — medium — `follow_zoom` calls `find_zoom_controller(widget)` with the dialog itself. A `QDialog` is its own window, so `widget.window()` returns the dialog, and the parent's controller is never checked first. The lookup falls through to `QApplication.topLevelWidgets()` and returns whichever controller it meets first. That can be the wrong one when several controllers exist (e.g. tests that have both a test-owned controller and `hub_window`). `ChartDialog` and `RepoDialog` avoid this by passing `parent`. Change the call to `find_zoom_controller(widget.parentWidget() or widget)`.
`pr_info/steps/step_4.md:70` — medium — TDD test 7 asserts each column width equals `tree.sizeHintForColumn(column)`. But `resizeColumnToContents` sets the width to `max(sizeHintForColumn, header().sectionSizeHint(column))`, so the assertion fails for any column whose header text is wider than its content. Assert against `max(tree.sizeHintForColumn(c), tree.header().sectionSizeHint(c))`, or only assert that the columns are wider after `announce(2.0)`.
`pr_info/steps/step_4.md:59` — low — The stated test pattern is a plain parent `QWidget` that owns a `ZoomController`. It cannot build `ExtraLabelsDialog` or `AddFavouriteDialog` (test 6, line 65): both need a `HubMainWindow`, and `AddFavouriteDialog.__init__` reads `window.model` and `window.tree`. Say that these two factories use `hub_window` and drive `hub_window.zoom_controller` / `set_zoom`.
`pr_info/steps/step_3.md:67` — low — UI test 5 checks only status short names and ignore-label names/descriptions. The issue's acceptance criterion needs each status line to show its description, actor and row colour, and no test checks that a status's description and `actor_text` appear in the Statuses section. Add both to the per-status assertion.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 48), change the `follow_zoom` design so it calls `find_zoom_controller(widget.parentWidget() or widget)` instead of `find_zoom_controller(widget)`. The parent window's controller is then found first, the same way `ChartDialog` and `RepoDialog` find it.
- In pr_info/steps/step_4.md TDD test 7 (around line 70), assert each column width against `max(tree.sizeHintForColumn(c), tree.header().sectionSizeHint(c))` instead of only `tree.sizeHintForColumn(c)`. The other option is to assert only that the columns are wider after `announce(2.0)`.
- In pr_info/steps/step_4.md (test pattern around line 59 and test 6 around line 65), state that the `ExtraLabelsDialog` and `AddFavouriteDialog` factories use the `hub_window` fixture and drive `hub_window.zoom_controller` / `set_zoom`, not a plain parent `QWidget`.
- In pr_info/steps/step_3.md UI test 5 (around line 67), extend the per-status assertion to check that each status's description and `actor_text` appear in the Statuses section.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
