# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:41 — high — `_sort_level` is described as "sorts children, returns extreme", so it reorders `_Node.children` in place. But `_reorder` (lines 79–82) computes `targets` first and only then reads `persistentIndexList()` and `_location(i)`. `_location` resolves `index.row()` through the current `children` list, so if that list is already sorted, persistent indexes, expand state and selection move to the wrong nodes after `sort()`. That breaks the acceptance criterion "expand state survives refreshes and sorts". Fix: write one recursive pass that fills `targets: dict[_Node, list[_Node]]` and returns each node's extreme value without changing `children`. Capture the locations before assigning `children` / `pos`. Drop the separate per-node `_target`, which would also re-run the subtree sort at every level.

pr_info/steps/step_3.md:89 — medium — Every `tests/hub/ui/test_*.py` file carries the module mark `pytestmark = pytest.mark.hub_ui_integration`, and the unit filter excludes that marker. Only `test_scale.py` names the marker in the plan. The new `test_tree_model_depth.py` needs the same `pytestmark` and the `pytest.importorskip("pytestqt")` / `("PySide6.QtWidgets")` guards. Steps 1, 2 and 3 should also say to run the hub/ui test files they change with `markers=["hub_ui_integration"]` (Qt is local). Without that, all of step 3's model verification can be skipped while the checks stay green.

pr_info/steps/step_2.md:77 — medium — `tests/hub/core/test_groups.py` is already about 640 lines. Step 2 (line 77) and step 4 (`pr_info/steps/step_4.md:47`) each add nested-tree tests to it, which will push it past the 750-line limit that `check_file_size` enforces. The plan should name a second test file, e.g. `tests/hub/core/test_groups_nesting.py` for the step-4 grouper tests, the same way `test_tree_model_apply.py` and `test_tree_model_roles.py` split `test_tree_model.py`.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 41 and lines 79–82), change the `_reorder` / `_sort_level` design so nothing reorders `_Node.children` in place before persistent indexes are captured. Specify one recursive pass that fills `targets: dict[_Node, list[_Node]]` and returns each node's extreme value without touching `children`. `_reorder` must read `persistentIndexList()` and capture each `_location(i)` before it assigns `children` / `pos`. Remove the separate per-node `_target` helper.
- In pr_info/steps/step_3.md (around line 89), say that the new `tests/hub/ui/test_tree_model_depth.py` must declare `pytestmark = pytest.mark.hub_ui_integration` and use the `pytest.importorskip("pytestqt")` / `pytest.importorskip("PySide6.QtWidgets")` guards like the other hub/ui test files. In steps 1, 2 and 3, add a verification instruction to run each hub/ui test file the step changes with `markers=["hub_ui_integration"]`.
- In pr_info/steps/step_2.md (line 77) and pr_info/steps/step_4.md (line 47), keep tests/hub/core/test_groups.py under the 750-line limit. Put the new nested-tree grouper tests in a new file such as `tests/hub/core/test_groups_nesting.py` and name that file in both steps.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:71 — medium — `_sync` removes rows at one level and then recurses into the kept children, so it computes each child's parent index (`_index_of_node`, through the parent's `pos`) after that level has already changed. The plan only reassigns `pos` in `_reorder` (line 84). The current code calls `_rebuild_pos()` right after each removal and insertion. Without that, a removal or insertion at depth ≥ 2 in the same snapshot as a removal from an earlier sibling at a higher level hands `beginRemoveRows`/`beginInsertRows` the wrong parent index, which corrupts persistent indexes and expand state. State that `_sync` refreshes `mnode.pos` after each removal run and after the append. Add a depth test that removes a higher-level sibling and changes a deeper level in one snapshot.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 71), state that `_sync` refreshes each node's `pos` mapping (as the current `_rebuild_pos()` does) right after every removal run and right after the append at that level, before it recurses into the kept children. That way `_index_of_node` hands `beginRemoveRows`/`beginInsertRows` the correct parent index at depth ≥ 2. Also add a planned test to `tests/hub/ui/test_tree_model_depth.py`: one snapshot that removes a higher-level sibling and also removes or inserts rows at a deeper level. It asserts that persistent indexes and expand state stay on the correct nodes.

**Changes**:

applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
