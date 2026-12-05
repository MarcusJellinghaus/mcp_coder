# review-plan review log 1

## Round 1 — 2026-12-05

**Findings**:

pr_info/steps/step_1.md:61 — low — The CLI-test import retarget names only `DispatchResult` and `DEFAULT_TEST_COMMAND`. `test_commands_output_lines.py:13` also imports `dispatch_workflow` from `mcp_coder.cli.commands.coordinator`, and step 1 removes that export, so this file needs a listed retarget to `mcp_coder.workflows.coordinator` too.
pr_info/steps/step_5.md:96 — low — Records tests cover only the trust-gate skip. The issue also says an issue skipped for having no workflow label gets no record, and no test checks that. Add one case, for example parametrize `test_untrusted_issue_gets_no_record` over both skip reasons.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 61), extend the CLI-test import retarget list to include `test_commands_output_lines.py:13`, retargeting its `dispatch_workflow` import from `mcp_coder.cli.commands.coordinator` to `mcp_coder.workflows.coordinator`.
- In pr_info/steps/step_5.md (around line 96), add a records test case asserting that an issue skipped for having no workflow label gets no record, e.g. by parametrizing `test_untrusted_issue_gets_no_record` over both skip reasons (untrusted author and no workflow label).

**Changes**:

applied
applied
applied
