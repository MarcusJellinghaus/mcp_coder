# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_1.md:83 — high — The test list leaves out two existing tests that pin the set of filterable columns, so adding `blocked_by` breaks them after step 1. `tests/hub/core/columns/test_filter_values.py::test_filterable_columns` (unit) expects exactly {repo, status, pr, jenkins, session, assigned_to, author}. `tests/hub/ui/test_filter_header.py::test_glyphs_are_painted_for_the_filterable_columns` (`hub_ui_integration`, runs in CI) asserts which visible columns get a filter glyph; `blocked_by` is visible by default and filterable. Add `"blocked_by"` to both in step 1.
pr_info/steps/summary.md:56 — medium — The "Modified" test list is missing `tests/hub/core/columns/test_filter_values.py` and `tests/hub/ui/test_filter_header.py`, which step 1 has to update (see the step_1.md finding above).
pr_info/steps/step_3.md:37 — low — `RowView.relation_prefix` keeps the docstring example "``↳⇢``" (`src/mcp_coder/hub/core/model.py:235`). After step 3, `⇢` can no longer appear, so the example is stale. Change it to `↳` while the plumbing stays.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (test list around line 83), add the two existing tests that pin the set of filterable columns, so step 1 updates them: add "blocked_by" to the expected set in tests/hub/core/columns/test_filter_values.py::test_filterable_columns, and add "blocked_by" to the expected glyph columns in tests/hub/ui/test_filter_header.py::test_glyphs_are_painted_for_the_filterable_columns.
- In pr_info/steps/summary.md (the 'Modified' test list around line 56), add tests/hub/core/columns/test_filter_values.py and tests/hub/ui/test_filter_header.py.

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
