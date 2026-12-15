# Step 13 — fix-conflict on the shared context

## Goal
Convert `fix-conflict`, which resolves in its own order, to the pipeline's context and workflow boundary.

## WHERE
- `src/mcp_coder/cli/context.py`: `resolve_fix_conflict_context`
- `src/mcp_coder/cli/pipeline.py`: `_run_workflow` picks the resolver by `entry.context`
- `src/mcp_coder/cli/registry.py`: `context` type widened to `Literal["workflow", "fix-conflict"] | None`;
  `fix-conflict` → `context="fix-conflict"`
- `src/mcp_coder/cli/commands/fix_conflict.py`: `execute_fix_conflict(args, ctx)`
- Tests: `tests/cli/test_context.py`, `tests/cli/test_pipeline.py`, fix-conflict command tests,
  `tests/cli/commands/conftest.py` module lists (remove `fix_conflict`)

## WHAT
```python
def resolve_fix_conflict_context(args: argparse.Namespace) -> CommandContext
```

## ALGORITHM
```
project_dir = resolve_project_dir(args.project_dir); log_command_startup("fix-conflict", project_dir); enable_crash_logging(project_dir, "fix-conflict")
auto_merge = resolve_auto_merge(args, project_dir)                      # right after crash logging
llm_method, _ = resolve_llm_method(args.llm_method); provider = parse_llm_method_from_args(llm_method)
mcp = resolve_mcp_config_path(args.mcp_config, project_dir=args.project_dir)
settings = resolve_claude_settings_path(args.settings, project_dir=args.project_dir) if args.settings else None   # least privilege
return CommandContext(project_dir, provider, mcp, settings, auto_merge=auto_merge)   # no resolve_claude_cwd, no issue flags
```
`_run_workflow`: `ctx = context.resolve_fix_conflict_context(args) if entry.context == "fix-conflict" else context.resolve_workflow_context(entry.name, args, auto_merge=entry.auto_merge)`.

## DATA
Handler: `return run_fix_conflict_workflow(ctx.project_dir, ctx.provider, ctx.mcp_config, ctx.settings_file, auto_merge=ctx.auto_merge)`.
Error texts come from the shared boundary with `entry.name == "fix-conflict"` ("Unexpected error in fix-conflict command").

## Tests (first)
- `tests/cli/test_context.py`: call order for fix-conflict (auto-merge right after crash logging; no Claude cwd;
  no issue flags); `--settings` absent → `resolve_claude_settings_path` not called and `settings_file is None`.
- `tests/cli/test_pipeline.py`: the `fix-conflict` entry uses `resolve_fix_conflict_context`.
- Move the fix-conflict resolution / boundary tests out of its command tests; the handler test checks the
  workflow call with `ctx` fields.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_13.md`. Implement step 13 only: write the
> fix-conflict context and pipeline tests first, then add `resolve_fix_conflict_context`, select it in
> `_run_workflow` via `entry.context == "fix-conflict"`, set the registry entry, and convert
> `execute_fix_conflict` to `(args, ctx)`. Keep fix-conflict's resolution order (auto-merge right after crash
> logging, no Claude cwd, `--settings` only when given) and its log texts and exit codes.
