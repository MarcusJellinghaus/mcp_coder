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

## Round 2 — 2026-12-14

**Findings**:

Round 2 review of the #1849 plan found two issues, both minor. The round-1 tasks are all in the plan files. Steps 1–6 cover every step of the issue and its "Done when" list.

pr_info/steps/step_2.md:45 — medium — The plan creates `self._delegate` inside `_setup_tree` instead of `__init__`. That triggers pylint W0201 (attribute-defined-outside-init), which is enabled in `pyproject.toml` and checked by the `implement_final` gate. Fix: keep `self._delegate = install_delegates(self.tree, self._columns)` in `HubMainWindow.__init__` where `CellDelegate(self.tree)` is today (`main_window.py:99`), and drop only the `setItemDelegate` line from `_setup_tree`.
pr_info/steps/step_6.md:25 — low — `MAX_CPU_TEXT` and `format_cpu` go into `hub/ui/stall.py`, but they share one size budget with `MAX_STALL_TEXT` in `hub/core/stall_text.py`, the Qt-free module for stall-record text. Fix: put `MAX_CPU_TEXT` and `format_cpu` in `stall_text.py` next to `MAX_STALL_TEXT`. `thread_cpu_times` and `watched_threads` stay in `stall.py`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 45), keep `self._delegate = install_delegates(self.tree, self._columns)` in `HubMainWindow.__init__`, where `CellDelegate(self.tree)` is created today (main_window.py:99), and only remove the `setItemDelegate` line from `_setup_tree`. This avoids pylint W0201 (attribute-defined-outside-init).
- In pr_info/steps/step_6.md (around line 25), place `MAX_CPU_TEXT` and `format_cpu` in `hub/core/stall_text.py` next to `MAX_STALL_TEXT`, since they share its size budget. Keep `thread_cpu_times` and `watched_threads` in `hub/ui/stall.py`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
