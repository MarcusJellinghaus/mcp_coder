# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_6.md:86 — high — The stop rule fires by mistake under `FakeEngine`. `FakeEngine.set_local_favourite` returns an already-resolved future (step_2.md:52, `_resolved_none()`), so `add_done_callback` runs at once on the UI thread and `added` is a direct call. `_on_added` therefore runs before any snapshot holds the row, `select_issue` returns False, and the "row still missing → write `pr_info/.blocked.txt` and stop" rule halts the step. Fix: apply the stop rule only to a real-engine test, or have the fake emit the next scripted snapshot before it returns.
pr_info/steps/step_6.md:121 — medium — This test can't work as written: "after the next snapshot containing the row, the row is selected and the dialog is closed". With the resolved fake future, the dialog accepts and shows `HIDDEN_MESSAGE` before that snapshot exists. Fix: load the snapshot with the row into the window before pressing OK, or have `FakeEngine.set_local_favourite` emit the next snapshot before it returns.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 86) and pr_info/steps/step_2.md (around line 52), change the plan so `FakeEngine.set_local_favourite` emits the next scripted snapshot, the one that holds the newly added row, before it returns its resolved future. `_on_added` then finds the row through `select_issue`, and the 'row still missing → write pr_info/.blocked.txt and stop' rule no longer fires by mistake under the fake. State this ordering explicitly in the step text.
- In pr_info/steps/step_6.md (around line 121), rewrite the 'after the next snapshot containing the row, the row is selected and the dialog is closed' test to match that fake behaviour. Pressing OK makes the fake emit the snapshot that holds the row. The test then asserts that the row is selected and the dialog is closed, and that `HIDDEN_MESSAGE` is not shown for a row that is visible.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

`pr_info/steps/step_1.md:23` — medium — Step 1 appends `LOCAL_FAVOURITES_SELECTOR` to `ROW_SELECTORS`, but `tests/hub/core/rows/test_basic.py::test_selector_specs` pins `ROW_SELECTORS == [ACTIVE_SELECTOR, GROUP_MEMBERS_SELECTOR, ALL_OPEN_SELECTOR, FAVOURITES_SELECTOR]`, so that test will fail. The step's WHERE and Tests lists don't name it. Add that file and its pin update to Step 1.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 23), add `tests/hub/core/rows/test_basic.py` to the WHERE and Tests lists. Have the step update the pin in `test_selector_specs` to `ROW_SELECTORS == [ACTIVE_SELECTOR, GROUP_MEMBERS_SELECTOR, ALL_OPEN_SELECTOR, FAVOURITES_SELECTOR, LOCAL_FAVOURITES_SELECTOR]`, and import `LOCAL_FAVOURITES_SELECTOR` there if needed.

**Changes**:

applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
