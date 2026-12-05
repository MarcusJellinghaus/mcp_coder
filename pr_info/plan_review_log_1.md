# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

pr_info/steps/step_1.md:212 — high — `.importlinter` already has 704 lines, and CI's file-size gate (`mcp-coder check file-size --max-lines 750`, which also counts non-Python files) checks it. The step adds about 63 lines: 5 for the layers comment, about 20 for `argparse_free_logic`, about 17 for `pyside6_library_isolation`, about 19 for `hub_core_ui_free` and 2 list entries. That makes about 767 lines and fails CI. The plan should shorten the new comment blocks to stay at or below 750 lines, and "Checks before the commit" should add `mcp__mcp-workspace__check_file_size(max_lines=750)`.
pr_info/steps/step_1.md:190 — medium — The probe revert check uses `git diff`, but `hub/core/__init__.py` is a new untracked file, so `git diff` shows nothing for it and cannot prove the probe import was removed. 7 of the 8 probes edit that file. The step should confirm the revert with `read_file` against the docstring in WHAT, or say to compare with `git status`/`read_file` for new files.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 212), make sure `.importlinter` stays at or below 750 lines after the step. It has 704 lines now. Shorten the new comment blocks for the layers contract, `argparse_free_logic`, `pyside6_library_isolation` and `hub_core_ui_free` so the step adds about 46 lines or fewer, not about 63. Also add `mcp__mcp-workspace__check_file_size(max_lines=750)` to the 'Checks before the commit' list.
- In pr_info/steps/step_1.md (around line 190), change the probe revert check. `hub/core/__init__.py` is a new untracked file, so `git diff` shows nothing for it. Have the step confirm the revert by reading the file with `read_file` and comparing it with the docstring given in WHAT. Keep `git diff` only for files that are already tracked.

**Changes**:

applied
applied
applied
