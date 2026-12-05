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

## Round 2 — 2026-12-05

**Findings**:

pr_info/steps/step_1.md:8 — high — The step prompt says "Do not edit `pr_info/TASK_TRACKER.md`". That rule comes from the plan-generation prompt (`prompts.md:304`), not from implementation. The implement prompt (`prompts.md:148,160,162`) requires the implementer to tick each sub-task `[ ]`→`[x]` in TASK_TRACKER. Without the ticks, the workflow sees step 1 as not done. Remove that sentence from the implementation prompt.
pr_info/steps/step_1.md:8 — high — "One commit at the end" and the checks list (line 203–204, "commit the eight files: `chore(architecture): …`") tell the implementer to commit. The implement workflow says "Do NOT commit — write the message to `pr_info/.commit_message.txt`" (`prompts.md:154-156`), because mcp-coder formats, commits and pushes itself. Change both places to "write the commit message to `pr_info/.commit_message.txt`".
pr_info/steps/step_1.md:198 — medium — Check 1 says "only the eight files in WHERE changed". In a real run the implementer also changes `pr_info/TASK_TRACKER.md` and writes `pr_info/.commit_message.txt`, so this check fails or misleads. Scope it to files outside `pr_info/`.
pr_info/steps/step_1.md:98 — low — The issue's `pyside6_library_isolation` comment must warn H1b that `mcp_coder.hub.ui.**` doesn't match the `hub.ui` package itself. The round-1 shortening dropped that warning. Put it back in the same 3 lines, e.g. "…H1b adds the ignore line(s) (`hub.ui.**` misses `hub.ui` itself) with the first import."

**Decisions**:

tasks

- In pr_info/steps/step_1.md around line 8, delete the sentence "Do not edit `pr_info/TASK_TRACKER.md`" from the implementation prompt. The implement workflow needs the implementer to tick each sub-task from `[ ]` to `[x]`.
- In pr_info/steps/step_1.md, line 8 ('One commit at the end') and lines 203-204 (the checks list that says to commit the eight files): replace the commit instruction with an instruction to write the commit message (`chore(architecture): …`) to `pr_info/.commit_message.txt`. Say explicitly that the implementer does not commit.
- In pr_info/steps/step_1.md around line 198, change check 1 so it checks only files outside `pr_info/`: only the eight files in WHERE changed there. Changes to `pr_info/TASK_TRACKER.md` and `pr_info/.commit_message.txt` are expected.
- In pr_info/steps/step_1.md around line 98, add back the warning that `mcp_coder.hub.ui.**` does not match the `hub.ui` package itself. Keep the `pyside6_library_isolation` comment at 3 lines, e.g. '…H1b adds the ignore line(s) (`hub.ui.**` misses `hub.ui` itself) with the first import.', so `.importlinter` stays at or below 750 lines.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-05

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
