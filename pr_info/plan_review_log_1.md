# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

`pr_info/steps/step_2.md:13` — medium — The WHERE list leaves out `tests/hub/core/columns/test_filter_values.py::test_filterable_columns`. That test pins the set of filterable column ids (`repo`, `status`, `pr`, `jenkins`, `session`, `assigned_to`, `author`), so it fails once `labels` is registered. Add it to the files to update, next to `test_column_filters.py`.

`pr_info/steps/summary.md:28` — medium — The plan does not say where a favourite that also carries a chosen label goes when Show favourites is off. `_passes` (`filters.py:167-171`) keeps that row because its `selected_by` (e.g. `("favourites", "extra_labels")`) is not only favourite selectors. `lift_favourites` is skipped, and `lift_label_groups` ignores the row because `selected_by != ("extra_labels",)`. It therefore shows as a loose node outside "Label: X". The issue says "rows that are also favourites follow the favourites rule". Decide the intended placement, define it in step 3, and add a test in `test_publish_extra_labels.py`.

`pr_info/steps/step_7.md:36` — low — In the `on_layout` sketch, `expanded &= keys` sits inside a nested function without `nonlocal`. That makes `expanded` local and raises `UnboundLocalError`. Use `expanded.intersection_update(keys)` or declare `nonlocal expanded`.

`pr_info/steps/step_1.md:13` — low — The issue asks for unit tests of the setting, but the only test of `DEFAULTS["view"] == {"extra_labels": []}` is optional here ("only if a test there pins DEFAULTS"). Make it a firm test, like the existing `DEFAULTS["favourites"]` check in `tests/hub/core/test_favourite_entries.py:27`.

`pr_info/steps/step_3.md:75` — low — The publish test that uses a `labels` column filter only works if the test registries include the columns: `build_snapshot` only uses filters for columns in `registries.columns`. Without them the filter is silently ignored and the assertion fails. The plan says to model the test on `test_publish_favourites.py`; say explicitly that `columns=COLUMNS` (or at least `LABELS_COLUMN`) must be passed.

**Decisions**:

tasks

- In pr_info/steps/step_2.md WHERE list (around line 13), add `tests/hub/core/columns/test_filter_values.py` next to `test_column_filters.py`, with an instruction to add `labels` to the expected filterable column ids pinned by `test_filterable_columns`.
- In pr_info/steps/summary.md (around line 28) and pr_info/steps/step_3.md, define where a favourite row that also carries a chosen label goes when Show favourites is off. Per the issue, "rows that are also favourites follow the favourites rule": the row must not appear as a loose node outside "Label: X". Set the placement explicitly, e.g. `lift_label_groups` treats rows whose `selected_by` contains `extra_labels` and otherwise only favourite selectors as label-group rows when favourites are not lifted. Add a matching test case to the `test_publish_extra_labels.py` plan.
- In pr_info/steps/step_7.md `on_layout` sketch (around line 36), replace `expanded &= keys` with `expanded.intersection_update(keys)` (or declare `nonlocal expanded`) to avoid UnboundLocalError.
- In pr_info/steps/step_1.md (around line 13), make the test asserting `DEFAULTS["view"] == {"extra_labels": []}` mandatory rather than optional, modelled on the existing `DEFAULTS["favourites"]` check in `tests/hub/core/test_favourite_entries.py:27`.
- In pr_info/steps/step_3.md (around line 75), state explicitly that the publish test using a `labels` column filter must pass registries with `columns=COLUMNS` (or at least `LABELS_COLUMN`), because `build_snapshot` ignores filters for columns that are not registered.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

`pr_info/steps/step_3.md:42` — low — The step says only "right after the favourites lift". It doesn't carry over the issue's constraint that the label lift must also run before #1806's group-header attention pass. If #1806 lands first, the step should say to call `lift_label_groups` before that pass, and to name it in the docstring stage list.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 42), add the issue's ordering rule: call `lift_label_groups` right after the favourites lift and before #1806's group-header attention pass, if that pass exists when this step is implemented. Also list `lift_label_groups` in that order in the docstring's stage list.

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
