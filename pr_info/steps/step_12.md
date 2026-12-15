# Step 12 — create-pr, fix-ci, implement, review-* on the shared context

## Goal
Convert the remaining workflow commands that share create-plan's resolution order to the context and the
workflow boundary from step 11. `create-pr` and `fix-ci` also resolve `--auto-merge`. Output, log texts,
resolution order and exit codes stay identical.

## WHERE
- Modified: `cli/context.py` (`auto_merge` keyword), `cli/registry.py` (field `auto_merge`), `cli/pipeline.py`
  (passes `auto_merge=entry.auto_merge`), `cli/commands/create_pr.py`, `fix_ci.py`, `implement.py`, `review.py`
- Tests: `tests/cli/test_context.py`, `tests/cli/test_registry.py`, `tests/cli/commands/conftest.py`,
  `tests/cli/commands/test_create_pr.py`, `test_fix_ci.py`, `test_implement.py`, `test_review.py`,
  `tests/cli/test_main.py` (`test_main_sets_workflow_before_dispatch`),
  `tests/integration/test_mcp_config_integration.py`

## WHAT
```python
# context.py — signature extended
def resolve_workflow_context(name: str, args: argparse.Namespace, *, auto_merge: bool = False) -> CommandContext

# registry.py — new CommandEntry field
    auto_merge: bool = False

# handlers (new signature)
def execute_create_pr(args: argparse.Namespace, ctx: CommandContext) -> int   # likewise fix_ci, implement,
                                                                               # review_plan, review_implementation
```

## ALGORITHM
```
resolve_workflow_context(name, args, *, auto_merge=False):
    ... unchanged up to issue flags ...
    merge = resolve_auto_merge(args, project_dir) if auto_merge else False      # after issue flags, as today
    return CommandContext(..., auto_merge=merge)

_run_workflow: ctx = context.resolve_workflow_context(entry.name, args, auto_merge=entry.auto_merge)
```

## DATA
Registry: `implement`, `review-plan`, `review-implementation` → `context="workflow"`;
`create-pr`, `fix-ci` → `context="workflow", auto_merge=True`.
Handlers pass the context fields positionally / by keyword exactly as they pass the local variables today, e.g.
`run_create_pr_workflow(ctx.project_dir, ctx.provider, ctx.mcp_config, ctx.settings_file, ctx.update_issue_labels, ctx.post_issue_comments, auto_merge=ctx.auto_merge)`.
`review.py`: `execute_review_plan(args, ctx)` → `_execute_review(ctx, REVIEW_PLAN)`; `_execute_review` keeps only
the `run_review_workflow(...)` call. `ReviewConfig.name` equals the registry names (`review-plan`,
`review-implementation`), so startup / crash-logging / error texts are unchanged.

## HOW
- Command modules drop the resolution imports, `OUTPUT` and the boundary; they keep their module logger only
  if still used. Type-only import of `CommandContext` under `TYPE_CHECKING`.
- `tests/cli/commands/conftest.py`: remove `create_pr`, `fix_ci`, `implement`, `review` from the
  `_mock_enable_crash_logging` list and `create_pr`, `implement` from the `_mock_resolve_claude_settings_path`
  list (`mcp_coder.cli.context` is already in both since step 11). `fix_conflict` stays until step 13.

## Tests (first)
- `tests/cli/test_context.py`: `auto_merge=True` calls `resolve_auto_merge` after the issue flags and sets
  `ctx.auto_merge`; `auto_merge=False` (default) does not call it.
- `tests/cli/test_registry.py`: the generic handler-signature test now covers the five converted entries.
- Command-module tests (`test_create_pr.py`, `test_fix_ci.py`, `test_implement.py`, `test_review.py`): the
  resolution / boundary tests are dropped where `test_context.py` / `test_pipeline.py` already cover the same
  case, otherwise moved there; what stays checks that each handler passes the `ctx` fields to its workflow
  function, called as `execute_x(args, ctx)`. Check the test count: no case lost without a counterpart.
- `tests/integration/test_mcp_config_integration.py` (no integration marker, so it runs in the unit suite):
  `test_implement_with_mcp_config_argument` calls `execute_implement(args)` and patches
  `mcp_coder.cli.commands.implement.resolve_project_dir` / `parse_llm_method_from_args`, which this step
  removes. Build a `CommandContext` (`project_dir=tmp_path`, `provider="claude"`,
  `mcp_config=temp_mcp_config`) and call `execute_implement(args, ctx)`; keep the
  `run_implement_workflow` patch and assert it receives the `mcp_config`.
- Tests that run `main()` or `pipeline.run_command` for one of the converted commands and patch only the
  handler now go through context resolution first, outside the autouse mocks of `tests/cli/commands/conftest.py`.
  Patch `mcp_coder.cli.context.resolve_workflow_context` (returning a `CommandContext`) there. Affected:
  `tests/cli/test_main.py::test_main_sets_workflow_before_dispatch[implement]`; search `tests/` for other
  `main()` calls with `create-pr`, `fix-ci`, `implement`, `review-plan`, `review-implementation`.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_12.md`. Implement step 12 only: write the
> auto-merge context test first, then add the `auto_merge` keyword to `resolve_workflow_context`, the
> `auto_merge` registry field, pass it from `_run_workflow`, set the registry entries, and convert
> `create_pr`, `fix_ci`, `implement` and both review commands to `execute_x(args, ctx)`. Update their tests,
> the `tests/cli/commands/conftest.py` module lists, `tests/integration/test_mcp_config_integration.py`
> (pass a `CommandContext`) and the `main()` tests that dispatch these commands with only the handler patched.
> Leave `fix_conflict` for step 13. Resolution order, log texts and exit codes stay identical.
