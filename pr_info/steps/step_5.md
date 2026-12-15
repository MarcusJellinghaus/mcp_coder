# Step 5 — `execute_coordinator` in `coordinator/commands.py`

## Goal
Move the coordinator's argument checks and arg mapping out of `main._handle_coordinator_command` into the
command module, so the registry (step 7) can point at one handler. This is the one new handler the issue allows.

## WHERE
- `src/mcp_coder/cli/commands/coordinator/commands.py`: new `execute_coordinator`
- `src/mcp_coder/cli/main.py`: the `coordinator` branch calls it; `_handle_coordinator_command` deleted
- Tests: `tests/cli/commands/coordinator/test_commands.py` (new tests), `tests/cli/test_main_coordinator.py`

## WHAT
```python
def execute_coordinator(args: argparse.Namespace) -> int:
    """Route `mcp-coder coordinator`: dry-run (Jenkins test) or dispatch run."""
```
Body = today's `_handle_coordinator_command` body, unchanged (same log texts and levels, same
`args.repo_name = args.repo` and `args.log_level = args.coordinator_log_level` mapping in dry-run mode).
It calls the module's own `execute_coordinator_test` / `execute_coordinator_run`.

## ALGORITHM
```
if args.dry_run:
    if not args.repo: error "--dry-run requires --repo NAME"; hint; return 1
    if not args.branch_name: error "--dry-run requires --branch-name BRANCH"; hint; return 1
    args.repo_name = args.repo; args.log_level = args.coordinator_log_level
    return execute_coordinator_test(args)
if not args.all and not args.repo: error "Either --all or --repo must be specified"; hint; return 1
return execute_coordinator_run(args)
```
Hint = `logger.log(OUTPUT, "Try 'mcp-coder coordinator --help' for more information.")`.

## HOW
- `commands.py` already imports `OUTPUT` and has a module logger.
- `main.py`: `from .commands.coordinator.commands import execute_coordinator` (top-level, like the other
  handlers until step 7); `elif args.command == "coordinator": return execute_coordinator(args)`.

## Tests (first)
- In `tests/cli/commands/coordinator/test_commands.py`, add `TestExecuteCoordinator`: missing `--repo` /
  `--branch-name` in dry-run → 1 and the error text; dry-run maps `repo_name` and `log_level` and calls
  `execute_coordinator_test` (patch `mcp_coder.cli.commands.coordinator.commands.execute_coordinator_test`);
  run without `--all`/`--repo` → 1; run with `--all` calls `execute_coordinator_run`.
- `tests/cli/test_main_coordinator.py`: repoint `patch("mcp_coder.cli.main.execute_coordinator_test")` /
  `..._run` to `mcp_coder.cli.commands.coordinator.commands.execute_coordinator_test` / `..._run`.
  Tests that capture the error logs by logger name now use the `commands` module's logger.

## DATA
`int` exit code, unchanged.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5 only: write the tests for
> `execute_coordinator` first, then move the body of `_handle_coordinator_command` from `cli/main.py` into
> `execute_coordinator(args)` in `src/mcp_coder/cli/commands/coordinator/commands.py`, have `main()` call it,
> delete `_handle_coordinator_command`, and repoint the coordinator patches in `tests/cli/test_main_coordinator.py`.
> Log texts, levels and exit codes stay identical.
