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

## Round 2 — 2026-12-15

**Findings**:

pr_info/steps/step_7.md:105 — medium — The plan imports `set_workflow` (`llm.run_context`), `set_traffic_log_context` (`mcp_workspace_github`, which loads PyGithub) and `ensure_truststore` at the top of `pipeline.py`. The issue's `pipeline.py` decision says these are "imported lazily". Top-level `mcp-coder --help` and `mcp-coder help` run through the pipeline as the hidden `help` entry, so once #1545 makes `import mcp_coder` lazy, `--help` still loads GitHub. That breaks the Goal "`--help` … don't pay for … GitHub". Fix: import `set_traffic_log_context` / `set_workflow` inside the `if name:` branch, and repoint the test patches to match.
pr_info/steps/summary.md:67 — medium — The summary says lazy loading of the pipeline keeps `llm.run_context`, `mcp_workspace_github` and `utils.ssl_setup` out of startup. That holds only for `--version` and `<cmd> --help`, not for top-level `--help` or `help`, which go through the pipeline. The claim hides the gap reported in the step_7.md:105 finding above.
pr_info/steps/step_11.md:9 — medium — Step 11 is too big for one commit. It adds `context.py`, the registry fields and `_run_workflow`, changes six handlers to `(args, ctx)`, and rewrites about 40 `execute_*(args)` test call sites in five command test files. It also edits `conftest.py`, the integration test, the `main()` tests and the new pipeline and context tests. Split it: first `context.py` + `_run_workflow` + create-plan as the pilot, then create-pr, fix-ci, implement and the two review commands. Each split leaves a working state, because the boundary is chosen per entry through `entry.context`.

**Decisions**:

tasks

- In pr_info/steps/step_7.md, stop importing `set_workflow` (`mcp_coder.llm.run_context`), `set_traffic_log_context` (`mcp_workspace_github`) and `ensure_truststore` at the top of `pipeline.py`. Import them inside the `if name:` branch (the workflow-command path), as the issue's lazy-import decision for `pipeline.py` requires, so that top-level `--help` and `help` do not load GitHub. Repoint the step's test patches to the source modules, because the lazily imported names are no longer attributes of `pipeline`.
- In pr_info/steps/summary.md (around line 67), fix the lazy-loading claim to match the corrected step 7: `llm.run_context`, `mcp_workspace_github` and `utils.ssl_setup` load only when a workflow command runs, not for `--version`, `<cmd> --help`, top-level `--help` or `help`.
- Split pr_info/steps/step_11.md into two steps. Step 11 adds `context.py`, the registry `context` field and `_run_workflow`, migrates the create-plan pilot to `(args, ctx)`, and updates create-plan's tests plus the pipeline/context/`main()` tests. A new step 12 migrates create-pr, fix-ci, implement and the two review commands, together with their test files, `conftest.py` and `tests/integration/test_mcp_config_integration.py`. Renumber the later step files and their references in summary.md, and make each step's test list and commit boundary leave a working state.

**Changes**:

applied
applied — set_traffic_log_context and set_workflow are now imported inside the if name: branch. One part differs from the task: ensure_truststore is imported lazily right before its call instead of under if name:, because the issue requires it to run for every entry, help included.
applied — reworded to match the corrected step 7 instead of the task's wording. utils.ssl_setup still loads for every entry, and mcp-coder help / --help <cmd> still load mcp_workspace_github, because they set the traffic-log context as they do today.
applied — conftest.py also changes in the new step 11, not only in step 12. Step 11 removes create_plan from the autouse mock lists and adds mcp_coder.cli.context. Otherwise every test under tests/cli/commands/ would fail after the pilot commit, because those mocks patch enable_crash_logging and resolve_claude_settings_path on create_plan, which no longer has them. Old steps 12–15 are now 13–16; step_1.md, summary.md and the step 13 registry Literal were updated to match.

## Round 3 — 2026-12-15

**Findings**:

`pr_info/steps/step_9.md:77` — medium — Step 9 turns every `add_*_parser` into a `configure_*` function that is reached only through a registry string target. Step 9 does not add these functions to `vulture_whitelist.py`; step 10 does (`step_10.md:51`). CI runs `vulture src tests vulture_whitelist.py --min-confidence 60`, so a push of step 9 on its own would fail CI. Fix: move the whitelist entries into step 9 and have step 10 only repoint them.

**Decisions**:

dismiss

**Changes**:

dismiss
