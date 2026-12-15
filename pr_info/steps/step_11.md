# Step 11 — `CommandContext` and the workflow boundary; create-plan as the pilot

## Goal
Introduce the shared context and the one workflow boundary, and convert `create-plan` to it. The pipeline
resolves a `CommandContext` once and wraps resolution + handler in one workflow boundary. The other workflow
commands keep their own resolution and boundary until step 12 (the boundary is chosen per entry through
`entry.context`, so both kinds coexist). Output, log texts, resolution order and exit codes stay identical.

## WHERE
- New: `src/mcp_coder/cli/context.py`
- Modified: `cli/registry.py` (field `context`), `cli/pipeline.py`, `cli/commands/create_plan.py`
- Tests: new `tests/cli/test_context.py`; `tests/cli/test_pipeline.py`, `tests/cli/test_registry.py`,
  `tests/cli/commands/conftest.py`, `tests/cli/commands/test_create_plan.py`, any test that runs `main()` /
  `run_command` for `create-plan` (search `tests/`)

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

def resolve_workflow_context(name: str, args: argparse.Namespace) -> CommandContext

# registry.py — new CommandEntry field
    context: Literal["workflow"] | None = None

# pipeline.py
def _run_workflow(entry: CommandEntry, args: argparse.Namespace) -> int

# handler (new signature)
def execute_create_plan(args: argparse.Namespace, ctx: CommandContext) -> int
```
`auto_merge` stays at its default here; step 12 adds the resolution and the registry flag (fields are added
by the step that first uses them; the dataclass field exists now because #1766 fixes `CommandContext`'s shape).

## ALGORITHM
```
resolve_workflow_context(name, args):                            # today's order, verbatim calls
    project_dir = resolve_project_dir(args.project_dir); log_command_startup(name, project_dir); enable_crash_logging(project_dir, name)
    project_dir = resolve_claude_cwd(project_dir); logger.debug(f"Project directory: {project_dir}")
    llm_method, _ = resolve_llm_method(args.llm_method); provider = parse_llm_method_from_args(llm_method)
    mcp = resolve_mcp_config_path(args.mcp_config, project_dir=args.project_dir); settings = resolve_claude_settings_path(args.settings, project_dir=args.project_dir)
    labels, comments = resolve_issue_interaction_flags(args, project_dir)
    return CommandContext(project_dir, provider, mcp, settings, labels, comments)

_run_workflow(entry, args):                       # called by run_command when entry.context is set
    from . import context  (lazy)
    try: ctx = context.resolve_workflow_context(entry.name, args); return load(entry.handler)(args, ctx)
    except ValueError as e: logger.error(f"Invalid project directory: {e}"); return 1
    except KeyboardInterrupt: logger.log(OUTPUT, "Operation cancelled by user."); return 1
    except Exception as e: logger.error(f"Unexpected error in {entry.name} command: {e}", exc_info=True); return 1
```
Never catch `BaseException` (a `WorkflowAbort` or `SystemExit` passes through). `args.project_dir` (raw,
`None` → CWD) is used for mcp / settings; the resolved dir for everything else, as today.

## DATA
Registry: `create-plan` → `context="workflow"`. Handler:
`return run_create_plan_workflow(args.issue_number, ctx.project_dir, ctx.provider, ctx.mcp_config, ctx.settings_file, ctx.update_issue_labels, ctx.post_issue_comments)`.

## HOW
- `run_command` (step 7) dispatches: help → groups → `if entry.context: return _run_workflow(entry, args)` →
  plain handler. `_run_workflow` runs inside the outer CLI boundary, so its own `except` clauses win.
- `create_plan.py` drops the resolution imports, `OUTPUT`, the logger if unused, and the boundary.
  Type-only import of `CommandContext` under `TYPE_CHECKING` to keep it light.
- `tests/cli/commands/conftest.py`: the autouse `_mock_enable_crash_logging` and
  `_mock_resolve_claude_settings_path` patch `"{mod}.enable_crash_logging"` / `"{mod}.resolve_claude_settings_path"`
  for a module list. Remove `mcp_coder.cli.commands.create_plan` from both lists (the names no longer exist
  there, so the patch would fail) and add `mcp_coder.cli.context` to both.

## Tests (first)
- `tests/cli/test_context.py`: with the resolvers patched on `mcp_coder.cli.context`, assert the call order
  (a shared `MagicMock` parent: project dir → startup → crash logging → Claude cwd → llm → mcp → settings →
  issue flags) and the returned `CommandContext`; mcp / settings get the raw `args.project_dir`.
- `tests/cli/test_pipeline.py`, with the `create-plan` entry: `ValueError` from resolution → 1 + "Invalid project
  directory: …"; `KeyboardInterrupt` → 1 + only "Operation cancelled by user." (no "CLI interrupted by user");
  `RuntimeError` from the handler → 1 + "Unexpected error in create-plan command: …"; `FileNotFoundError`
  from `resolve_mcp_config_path` → the "Unexpected error" branch; a `BaseException` subclass propagates.
  These tests live outside `tests/cli/commands/`, so its autouse mocks don't apply: the `ValueError` /
  `KeyboardInterrupt` / handler-error cases patch `mcp_coder.cli.context.resolve_workflow_context`; the
  `FileNotFoundError` case patches the resolvers before `resolve_mcp_config_path` on `mcp_coder.cli.context`,
  including `enable_crash_logging` (which otherwise writes crash logs and repoints the worker's faulthandler).
- `tests/cli/test_registry.py`: context entries' handlers take `["args", "ctx"]`; others `["args"]`.
- `tests/cli/commands/test_create_plan.py`: the resolution / boundary tests move into the two files above;
  what stays checks that `execute_create_plan(args, ctx)` passes `args.issue_number` and the `ctx` fields to
  `run_create_plan_workflow`.
- Search `tests/` for `main()` / `run_command` calls with `create-plan` that patch only the handler; patch
  `mcp_coder.cli.context.resolve_workflow_context` (returning a `CommandContext`) there.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_11.md`. Implement step 11 only: write
> `tests/cli/test_context.py` and the new pipeline / registry tests first, then add `cli/context.py`
> (`CommandContext`, `resolve_workflow_context`), the `context` registry field and `_run_workflow` in the
> pipeline, and convert `create_plan` to `execute_create_plan(args, ctx)`. Leave the other workflow commands
> for step 12 and fix-conflict for step 13. Update `tests/cli/commands/conftest.py` (drop `create_plan`, add
> `mcp_coder.cli.context`) and patch `mcp_coder.cli.context.resolve_workflow_context` in tests that run
> `main()` / the pipeline for `create-plan` with only the handler patched. Resolution order, log texts and
> exit codes stay identical.
