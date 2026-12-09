# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

`pr_info/steps/step_3.md:73` — medium — The step's allow-list says only `platform.system`, `shutil.which`, `execute_subprocess` and `TASKS_JSON_TEMPLATE` patch targets on `workspace` may remain. It leaves out the conftest line `mcp_coder.workflows.vscodeclaude.workspace.get_vscodeclaude_config`, which must stay because `create_workspace_file` still uses it. The summary's grep covers `tests/**/*.py`, so it reports conftest. An implementer following the list literally would delete that patch, and the `create_workspace_file` tests in `test_workspace.py` and `test_workspace_untrusted.py` would then read the real `labels.json` without failing. Add the conftest `get_vscodeclaude_config` line to the allowed leftovers.
`pr_info/steps/step_2.md:52` — low — Step 7 says to paste `test_create_startup_script_windows` and `test_create_startup_script_intervention` into `test_startup_script.py` "unchanged". Step 8 then runs a `replace_all` retarget of `...workspace.platform.system` on that same file, which also changes those two methods. The issue allows this retarget, but the plan should say it applies to the moved methods, so the implementer doesn't see a contradiction or exclude them by hand.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 73), add the conftest patch target `mcp_coder.workflows.vscodeclaude.workspace.get_vscodeclaude_config` to the list of allowed leftover `workspace` patch targets. Note that it must stay because `create_workspace_file` still uses `get_vscodeclaude_config`, so the implementer does not delete it.
- In pr_info/steps/step_2.md (around line 52), make clear that step 8's `replace_all` retarget of `...workspace.platform.system` in `test_startup_script.py` also applies to the moved `test_create_startup_script_windows` and `test_create_startup_script_intervention` methods. Either reword step 7's "unchanged" to say they are pasted as-is and then retargeted in step 8, or add a note to step 8.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
