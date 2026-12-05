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

## Round 2 — 2026-12-05

**Findings**:

pr_info/steps/step_2.md:76 — high — `move_file` of `test_issue_stats.py` breaks its `test_labels_config` fixture. The fixture builds `Path(__file__).parent.parent.parent.parent / "workflows" / "config" / "test_labels.json"` (`tests/cli/commands/coordinator/test_issue_stats.py:33`). From `tests/workflows/coordinator/` that resolves to `<repo>/workflows/config/test_labels.json`, which does not exist, so the tests fail with FileNotFoundError. This path fix is not on the step's allowed-edit list, so the implementer will write `.blocked.txt`. The step should name the path fix as an explicit allowed edit, e.g. `Path(__file__).parent.parent / "config" / "test_labels.json"`.
pr_info/steps/step_1.md:80 — medium — The verify search for `DUPLICATE_PROTECTION_SECONDS` in `.py` files will not come back empty. `src/mcp_coder/jenkins_tools/watch_prs.py:44` has a comment naming mcp-workspace's own constant of that name. That match can lead to an out-of-scope comment edit or a needless stop. The step should exclude this file from the search, or say this match is expected.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 76), add an explicit allowed edit for the moved `test_issue_stats.py`: change the `test_labels_config` fixture path from `Path(__file__).parent.parent.parent.parent / "workflows" / "config" / "test_labels.json"` to `Path(__file__).parent.parent / "config" / "test_labels.json"`, so it resolves correctly from `tests/workflows/coordinator/`.
- In pr_info/steps/step_1.md (around line 80), update the `DUPLICATE_PROTECTION_SECONDS` verify search: say that the comment match in `src/mcp_coder/jenkins_tools/watch_prs.py:44`, which refers to mcp-workspace's own constant, is expected and must not be edited, or exclude that file from the search.

**Changes**:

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
