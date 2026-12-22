# review-implementation review log 1

## Round 1 — 2026-12-22

**Findings**:

src/mcp_coder/workflows/vscodeclaude/helpers.py:89 — medium — The same lookup is written in five places: get the status, then its `vscodeclaude` block, or `None` when either is missing. The copies are helpers.py:89, startup_script.py:127, status_file.py:104, workspace.py:188 and issues.py:79-83. Decision 2 and "no label rule written twice" ask for this to be answered once in the model, e.g. `LabelCatalogue.vscodeclaude(name) -> VSCodeClaude | None`.
src/mcp_coder/workflows/vscodeclaude/status.py:80 — low — "First status label of an issue" is written again as `next(iter(status_labels(...)), None)`, here and at status.py:98, although this module already imports `get_issue_status` (issue_helpers.py:58), which does the same. services/branch_info.py:60 `_pick_status_label` is another copy. One helper should own this rule.
src/mcp_coder/hub/core/cycles/launch_bot_records.py:112 — low — The catalogue is still loaded only when a park record exists, but the rewritten tests no longer check that. The removed `loads == 0` assertion has no replacement. Without it, nothing shows that a run without park records keeps its replacements when the labels file is broken.
tests/workflows/coordinator/test_issue_stats.py:130 — low — `test_load_labels_config_valid` and `test_load_labels_config_with_ignore_labels` (line 137) only check the keys of a JSON fixture dict. They are named after the deleted `load_labels_config` and test no code in `src/`. Delete them, or rewrite them against `catalogue_from_config`.

**Decisions**:

tasks

- Add a single model method, e.g. `LabelCatalogue.vscodeclaude(name) -> VSCodeClaude | None`, that returns the status's `vscodeclaude` block or None when the status or the block is missing; replace the five copies of that lookup with it (src/mcp_coder/workflows/vscodeclaude/helpers.py:89, startup_script.py:127, status_file.py:104, workspace.py:188, issues.py:79-83) and add a unit test for the method covering unknown status, status without a vscodeclaude block, and status with one.
- Make one helper own 'first status label of an issue': replace `next(iter(status_labels(...)), None)` at src/mcp_coder/workflows/vscodeclaude/status.py:80 and status.py:98 with the already-imported `get_issue_status` (issue_helpers.py:58), and have services/branch_info.py `_pick_status_label` delegate to the same helper instead of re-implementing it.
- In the tests for src/mcp_coder/hub/core/cycles/launch_bot_records.py, restore the check that the label catalogue is not loaded when no park record exists: add a test where the labels file is broken (or the loader is mocked to count calls) and the run has no park records, asserting zero catalogue loads and that the replacements are kept.
- In tests/workflows/coordinator/test_issue_stats.py, remove `test_load_labels_config_valid` (line 130) and `test_load_labels_config_with_ignore_labels` (line 137), which only inspect a fixture dict; if equivalent coverage is missing, replace them with tests that call `catalogue_from_config` on the same fixtures and assert on the resulting catalogue (including ignore labels).

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-22

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
