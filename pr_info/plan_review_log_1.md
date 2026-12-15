# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

pr_info/steps/step_11.md:12 — medium — `tests/integration/test_mcp_config_integration.py` has no integration marker, so it runs in the unit suite. It calls `execute_implement(args)` and patches `mcp_coder.cli.commands.implement.resolve_project_dir` and `parse_llm_method_from_args`. Step 11 removes both names from `implement.py` and changes the handler to `(args, ctx)`, which breaks this test. Neither step 11's test list nor the summary's "Modified (tests)" list names the file.
pr_info/steps/step_11.md:72 — medium — From step 11 the pipeline resolves `CommandContext` before calling the handler. Tests that run `main()` for a workflow command and patch only the handler will then run the real resolution chain: `resolve_project_dir`, `enable_crash_logging`, the config lookups. One example is `tests/cli/test_main.py::test_main_sets_workflow_before_dispatch[implement]`. These tests sit outside the autouse mocks in `tests/cli/commands/conftest.py`, which exist to keep crash logging from writing files and from repointing the worker's faulthandler. The new `tests/cli/test_pipeline.py` context tests (line 85) have the same problem. The step should say to patch `mcp_coder.cli.context.resolve_workflow_context` (or the resolvers) in such tests.
pr_info/steps/step_10.md:54 — medium — After step 10 deletes the four parser modules, `tests/cli/test_parsers.py`, `test_workflow_parsers.py`, `test_interactive_parsers.py` and `test_gh_parsers.py` stay behind, named after modules that no longer exist. Their argument checks now cover `configure_*` functions in the command modules. Neither the plan nor the summary moves these tests to the command modules' test files (or to `test_main.py` for `create_parser`). That breaks "tests mirror source structure" and the refactoring rule "map each test to the module it calls".
pr_info/steps/step_15.md:29 — medium — The acceptance criterion "Recorded before / after in the PR" depends on a manual "copy the two tables into the PR description when the PR is written". The create-pr workflow deletes `pr_info/`, and no step makes sure the numbers reach the PR body. One fix: put the tables in step 15's commit message, or in a committed location the PR summary is built from.

**Decisions**:

tasks

- In pr_info/steps/step_11.md, add `tests/integration/test_mcp_config_integration.py` to the step's test list. Tell the implementer to update it for the `(args, ctx)` handler signature: build a `CommandContext` instead of patching `mcp_coder.cli.commands.implement.resolve_project_dir` and `parse_llm_method_from_args`, which step 11 removes. Also add the file to the 'Modified (tests)' list in the plan summary.
- In pr_info/steps/step_11.md, add an instruction for tests that run `main()` or the pipeline for a workflow command while patching only the handler. Examples: `tests/cli/test_main.py::test_main_sets_workflow_before_dispatch[implement]` and the new context tests in `tests/cli/test_pipeline.py`. These tests must patch `mcp_coder.cli.context.resolve_workflow_context` (or the individual resolvers) so that `resolve_project_dir`, `enable_crash_logging` and the config lookups do not run for real. Name the affected test files in the step's test list.
- In pr_info/steps/step_10.md and the plan summary, add moving the argument tests out of `tests/cli/test_parsers.py`, `tests/cli/test_workflow_parsers.py`, `tests/cli/test_interactive_parsers.py` and `tests/cli/test_gh_parsers.py`. Each test goes to the test file of the command module that now owns its `configure_*` function; tests of `create_parser` go to `tests/cli/test_main.py`. Then delete the four old test files.
- In pr_info/steps/step_15.md, replace the manual 'copy the two tables into the PR description' instruction with a step that writes the before/after tables into a committed location that survives the deletion of `pr_info/`. Either include them in step 15's commit message, or add them to the file or section the PR summary is built from, so the 'Recorded before / after in the PR' acceptance criterion is met.

**Changes**:

applied
applied
applied
applied
applied
