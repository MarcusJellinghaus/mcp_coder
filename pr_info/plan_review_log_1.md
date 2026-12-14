# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_1.md:27 — medium — `HubTreeModel.flags()` (`tree_model.py:647`) is a Python override that returns exactly what Qt's built-in `QAbstractItemModel::flags` returns (Enabled|Selectable for a valid index, none otherwise). `QTreeView::drawRow` calls `model->flags()` for each painted cell, so this costs about one call into Python per cell per repaint (~238 for 17 rows), the same size as the cuts the plan makes. This is from reading the code, not measured. Fix: delete the override in step 1 and keep a test that checks the flags of a valid and an invalid index.
pr_info/steps/step_2.md:90 — medium — The counting wrappers in `test_repaint_calls.py` leave out `HubTreeModel.flags`. Calls into Python through `flags` (or any other overridden method that is not counted) are therefore not bounded, and the "sum ≤ 1,200" bound understates the real number of calls. Fix: count `flags`, plus any other `HubTreeModel`/delegate override reached during paint, such as `headerData` if the header is repainted.
pr_info/steps/step_2.md:94 — low — The fixed tree contains a label-only group, but the setup never expands the tree (`expandAll`). The group's children would not be painted, so the count would cover fewer than the stated 17 rows.
pr_info/steps/step_3.md:30 — low — The two parts of step 3 disagree on where the switch interval is set. HOW puts `sys.setswitchinterval` inside the outer `try`, after `_quiet_bot_loggers()`. The ALGORITHM (lines 42–45) calls it before `try:`. Pick one so the restore in `finally` always matches the call that set it.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add removing the `HubTreeModel.flags()` override (tree_model.py:647) to step 1, since it returns the same as Qt's built-in `QAbstractItemModel::flags`. Also add a test that checks `flags()` returns Enabled|Selectable for a valid index and no flags for an invalid index.
- In pr_info/steps/step_2.md (around line 90), extend the counting wrappers in `test_repaint_calls.py` to count `HubTreeModel.flags`, plus every other `HubTreeModel` or delegate override reached during paint, such as `headerData` if the header is repainted. Adjust the stated sum bound so it covers these calls too.
- In pr_info/steps/step_2.md (around line 94), add `expandAll()` (or an explicit expand of the label-only group) to the test setup, so that all 17 stated rows, including the group's children, are painted and counted.
- In pr_info/steps/step_3.md, make HOW (line 30) and ALGORITHM (lines 42–45) agree on where `sys.setswitchinterval` is called. Use one placement in both, so the restore in `finally` only runs after the call that set the interval.

**Changes**:

applied
applied
applied
applied
applied
