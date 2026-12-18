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
