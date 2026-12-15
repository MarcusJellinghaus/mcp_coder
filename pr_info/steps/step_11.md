# Step 11 — `CommandContext` and the workflow boundary (create-plan, create-pr, fix-ci, implement, review-*)

## Goal
The six workflow commands that share one resolution order stop repeating ~25 lines of resolution and an
~18-line `except` block. The pipeline resolves a `CommandContext` once and wraps resolution + handler in one
workflow boundary. Output, log texts, resolution order and exit codes stay identical.

## WHERE
- New: `src/mcp_coder/cli/context.py`
- Modified: `cli/registry.py` (fields `context`, `auto_merge`), `cli/pipeline.py`,
  `cli/commands/create_plan.py`, `create_pr.py`, `fix_ci.py`, `implement.py`, `review.py`
- Tests: new `tests/cli/test_context.py`; `tests/cli/test_pipeline.py`, `tests/cli/test_registry.py`,
  `tests/cli/commands/conftest.py`, the tests of the five command modules, `tests/cli/test_main.py`
  (`test_main_sets_workflow_before_dispatch`), `tests/integration/test_mcp_config_integration.py`

## WHAT
```python
# cli/context.py — imported only lazily by the pipeline; its own imports are top-level
@dataclass(frozen=True)
class CommandContext:
    project_dir: Path
    provider: str
    mcp_config: str | None = None
    settings_file: str | None = None
    update_issue_labels: bool = False
    post_issue_comments: bool = False
    auto_merge: bool = False

def resolve_workflow_context(name: str, args: argparse.Namespace, *, auto_merge: bool) -> CommandContext

# registry.py — new CommandEntry fields
    context: Literal["workflow", "fix-conflict"] | None = None
    auto_merge: bool = False

# pipeline.py
def _run_workflow(entry: CommandEntry, args: argparse.Namespace) -> int

# handlers (new signature)
def execute_create_plan(args: argparse.Namespace, ctx: CommandContext) -> int   # likewise create_pr, fix_ci,
                                                                                  # implement, review_plan, review_implementation
```

## ALGORITHM
```
resolve_workflow_context(name, args, *, auto_merge):            # today's order, verbatim calls
    project_dir = resolve_project_dir(args.project_dir); log_command_startup(name, project_dir); enable_crash_logging(project_dir, name)
    project_dir = resolve_claude_cwd(project_dir); logger.debug(f"Project directory: {project_dir}")
    llm_method, _ = resolve_llm_method(args.llm_method); provider = parse_llm_method_from_args(llm_method)
    mcp = resolve_mcp_config_path(args.mcp_config, project_dir=args.project_dir); settings = resolve_claude_settings_path(args.settings, project_dir=args.project_dir)
    labels, comments = resolve_issue_interaction_flags(args, project_dir)
    merge = resolve_auto_merge(args, project_dir) if auto_merge else False; return CommandContext(...)

_run_workflow(entry, args):                       # called by run_command when entry.context is set
    from . import context  (lazy)
    try: ctx = context.resolve_workflow_context(entry.name, args, auto_merge=entry.auto_merge); return load(entry.handler)(args, ctx)
    except ValueError as e: logger.error(f"Invalid project directory: {e}"); return 1
    except KeyboardInterrupt: logger.log(OUTPUT, "Operation cancelled by user."); return 1
    except Exception as e: logger.error(f"Unexpected error in {entry.name} command: {e}", exc_info=True); return 1
```
Never catch `BaseException` (a `WorkflowAbort` or `SystemExit` passes through). `args.project_dir` (raw,
`None` → CWD) is used for mcp / settings; the resolved dir for everything else, as today.

## DATA
Registry: `create-plan`, `implement`, `review-plan`, `review-implementation` → `context="workflow"`;
`create-pr`, `fix-ci` → `context="workflow", auto_merge=True`.
Handlers pass the context fields positionally / by keyword exactly as they pass the local variables today, e.g.
`run_create_plan_workflow(args.issue_number, ctx.project_dir, ctx.provider, ctx.mcp_config, ctx.settings_file, ctx.update_issue_labels, ctx.post_issue_comments)`.
`review.py`: `execute_review_plan(args, ctx)` → `_execute_review(ctx, REVIEW_PLAN)`; `_execute_review` keeps only
the `run_review_workflow(...)` call. `ReviewConfig.name` equals the registry names (`review-plan`,
`review-implementation`), so startup / crash-logging / error texts are unchanged.

## HOW
- `run_command` (step 7) dispatches: help → groups → `if entry.context: return _run_workflow(entry, args)` →
  plain handler. `_run_workflow` runs inside the outer CLI boundary, so its own `except` clauses win.
- Command modules drop the resolution imports, `OUTPUT` and the boundary; they keep their module logger only
  if still used. Type-only import of `CommandContext` under `TYPE_CHECKING` to keep them light.
- `tests/cli/commands/conftest.py`: the autouse `_mock_enable_crash_logging` and
  `_mock_resolve_claude_settings_path` patch `"{mod}.enable_crash_logging"` / `"{mod}.resolve_claude_settings_path"`
  for a module list; replace the converted modules in those lists with `mcp_coder.cli.context`.

## Tests (first)
- `tests/cli/test_context.py`: with the resolvers patched on `mcp_coder.cli.context`, assert the call order
  (a shared `MagicMock` parent: project dir → startup → crash logging → Claude cwd → llm → mcp → settings →
  issue flags → auto-merge) and the returned `CommandContext`; mcp / settings get the raw `args.project_dir`;
  `auto_merge=False` does not call `resolve_auto_merge`.
- `tests/cli/test_pipeline.py`: for a context entry, `ValueError` from resolution → 1 + "Invalid project
  directory: …"; `KeyboardInterrupt` → 1 + only "Operation cancelled by user." (no "CLI interrupted by user");
  `RuntimeError` from the handler → 1 + "Unexpected error in create-plan command: …"; `FileNotFoundError`
  from `resolve_mcp_config_path` → the "Unexpected error" branch; a `BaseException` subclass propagates.
- `tests/cli/test_registry.py`: context entries' handlers take `["args", "ctx"]`; others `["args"]`.
- Command-module tests: the resolution / boundary tests move into the two files above; what stays tests that
  each handler passes `ctx` fields and `args` to its workflow function, called as `execute_x(args, ctx)`.
- `tests/integration/test_mcp_config_integration.py` (no integration marker, so it runs in the unit suite):
  `test_implement_with_mcp_config_argument` calls `execute_implement(args)` and patches
  `mcp_coder.cli.commands.implement.resolve_project_dir` / `parse_llm_method_from_args`, which this step
  removes. Build a `CommandContext` (`project_dir=tmp_path`, `provider="claude"`,
  `mcp_config=temp_mcp_config`) and call `execute_implement(args, ctx)`; keep the
  `run_implement_workflow` patch and assert it receives the `mcp_config`.
- Tests that run `main()` or `pipeline.run_command` for a workflow command and patch only the handler now
  go through context resolution first. That happens outside the autouse mocks in
  `tests/cli/commands/conftest.py`. Without a patch, `resolve_project_dir`, `enable_crash_logging`
  (which writes crash logs and repoints the worker's faulthandler) and the config lookups run for real. Such tests patch
  `mcp_coder.cli.context.resolve_workflow_context` (returning a `CommandContext`) or the individual
  resolvers on `mcp_coder.cli.context`. Affected: `tests/cli/test_main.py::test_main_sets_workflow_before_dispatch[implement]`
  and every context-entry test in `tests/cli/test_pipeline.py` (the `ValueError` / `KeyboardInterrupt` /
  handler-error cases patch `resolve_workflow_context`; the `FileNotFoundError` case patches the resolvers
  before `resolve_mcp_config_path`, including `enable_crash_logging`). Search `tests/` for other `main()`
  calls with `create-plan`, `create-pr`, `fix-ci`, `implement`, `review-plan`, `review-implementation` and
  apply the same patch.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_11.md`. Implement step 11 only: write
> `tests/cli/test_context.py` and the new pipeline / registry tests first, then add `cli/context.py`
> (`CommandContext`, `resolve_workflow_context`), the `context` / `auto_merge` registry fields and
> `_run_workflow` in the pipeline, and convert `create_plan`, `create_pr`, `fix_ci`, `implement` and both
> review commands to `execute_x(args, ctx)`. Leave `fix_conflict` for step 12. Repoint the autouse mocks in
> `tests/cli/commands/conftest.py`, update `tests/integration/test_mcp_config_integration.py` to pass a
> `CommandContext`, and patch `mcp_coder.cli.context.resolve_workflow_context` in tests that run `main()` /
> the pipeline for a workflow command with only the handler patched. Resolution order, log texts and exit
> codes stay identical.
