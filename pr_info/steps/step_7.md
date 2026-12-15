# Step 7 — Pipeline and lazy dispatch

## Goal
`main()` no longer imports any handler. It parses, looks the command up in the registry, runs the validate
hook, and hands over to `pipeline.run_command`. The pipeline does today's `main()` work in today's order and
imports the handler per call. The `elif` chain, the `_handle_*_command` functions, `_INFO_COMMANDS`,
`_command_name`, `_resolve_log_level` and `_detailed_log_file` leave `main.py`. `execute_config` is removed.
Parsers stay where they are in this step (`create_parser()` unchanged).

## WHERE
- New: `src/mcp_coder/cli/pipeline.py`
- Modified: `cli/registry.py`, `cli/help.py`, `cli/main.py`, `cli/commands/init.py`, `cli/commands/config.py`,
  `vulture_whitelist.py`
- Tests: new `tests/cli/test_pipeline.py`, `tests/cli/test_startup_imports.py`; `tests/cli/test_registry.py`,
  `tests/cli/test_main.py`, `tests/cli/test_main_coordinator.py`, `tests/cli/commands/test_check_file_sizes.py`,
  `test_install.py`, `test_setup_command.py`, `test_verify.py`, `test_gh_tool_merge_pr.py`,
  `coordinator/test_commands_output_lines.py`, `tests/icoder/test_cli_icoder_parser.py`, config tests

## WHAT
```python
# cli/registry.py — new fields on CommandEntry
    handler: str | None = None        # "module:function"; None for groups
    log_level: str = "OUTPUT"         # "INFO" for coordinator
    validate: str | None = None       # "module:function(args, parser)"; only init
    required_error: str | None = None # groups: "subcommand required" error text, verbatim
    required_debug: str | None = None # groups: optional DEBUG text, verbatim

def load(target: str) -> Callable[..., Any]        # getattr(importlib.import_module(mod), fn)
def command_name(args: argparse.Namespace) -> str | None   # today's _command_name; None without a command
def entry_for(args: argparse.Namespace) -> CommandEntry    # ENTRIES[command_name(args)] or ENTRIES["help"]

# cli/help.py
def execute_help(args: argparse.Namespace) -> int   # print(get_help_text()); return 0

# cli/pipeline.py
def run_command(entry: CommandEntry, args: argparse.Namespace) -> int
def _resolve_log_level(entry: CommandEntry, args: argparse.Namespace) -> str
def _detailed_log_file(workflow: str | None) -> str | None   # moved unchanged from main.py

# cli/commands/init.py
def validate_init_args(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None
    # if args.dry_run and not args.update: parser.error("--dry-run requires --update")
```
`registry.py` may import `argparse` / `importlib` (stdlib) and stays free of `mcp_coder` imports.

## ALGORITHM
```
main(): reconfigure stdout/stderr to UTF-8
        parser = create_parser(); args = parser.parse_args()
        entry = entry_for(args)
        if entry.validate: load(entry.validate)(args, parser)       # before any logging, as today
        from . import pipeline  (lazy); return pipeline.run_command(entry, args)

run_command(entry, args):
        name = command_name(args); workflow = None
        if name:
            from ..mcp_workspace_github import set_traffic_log_context   (lazy)
            from ..llm.run_context import set_workflow                   (lazy)
            set_traffic_log_context(name); workflow = name.replace(" ", "-"); set_workflow(workflow)
        level = _resolve_log_level(entry, args); args.log_level = level
        log_file = _detailed_log_file(workflow); setup_logging("INFO", log_file, console_level=level) if log_file else setup_logging(level)
        from ..utils.ssl_setup import ensure_truststore  (lazy); ensure_truststore()   # every entry, help included
        try:  logger.debug(f"Starting mcp-coder CLI: command={args.command}, log_level={args.log_level}")
              if args.help or entry.hidden: return load(ENTRIES["help"].handler)(args)
              if entry.kind == "group": debug(required_debug) if set; error(required_error);
                                        log(OUTPUT, f"Try 'mcp-coder {entry.name} --help' for more information."); return 1
              return load(entry.handler)(args)
        except KeyboardInterrupt: logger.info("CLI interrupted by user"); logger.log(OUTPUT, "Operation cancelled by user."); return 1
        except Exception as e: logger.error(f"Unexpected error in CLI: {e}", exc_info=True); return 2

_resolve_log_level: args.log_level if not None, else entry.log_level
```
`entry_for` uses the parsed command (so `--help coordinator` keeps the INFO default and
`--help init --dry-run` still exits 2 via the validate hook, as today); the help routing happens inside the
pipeline.

## DATA
Handler targets (`mcp_coder.cli.` prefix omitted):
| entry | handler |
|---|---|
| help | `help:execute_help` |
| init | `commands.init:execute_init` (validate `commands.init:validate_init_args`) |
| install / setup / verify | `commands.install:execute_install`, `commands.setup:execute_setup`, `commands.verify:execute_verify` |
| prompt / commit | `commands.prompt:execute_prompt`, `commands.commit:execute_commit_auto` |
| implement / icoder / hub / rebase | `commands.implement:execute_implement`, `commands.icoder:execute_icoder`, `commands.hub:execute_hub`, `commands.rebase:execute_rebase` |
| create-plan / review-plan / review-implementation | `commands.create_plan:execute_create_plan`, `commands.review:execute_review_plan`, `commands.review:execute_review_implementation` |
| create-pr / fix-conflict / fix-ci | `commands.create_pr:execute_create_pr`, `commands.fix_conflict:execute_fix_conflict`, `commands.fix_ci:execute_fix_ci` |
| coordinator | `commands.coordinator.commands:execute_coordinator`, `log_level="INFO"` |
| check branch-status / file-size | `commands.check_branch_status:execute_check_branch_status`, `commands.check_file_sizes:execute_check_file_sizes` |
| gh-tool get-base-branch / checkout-issue-branch | `commands.gh_tool:execute_get_base_branch`, `commands.gh_tool:execute_checkout_issue_branch` |
| gh-tool define-labels / issue-stats | `commands.define_labels:execute_define_labels`, `commands.coordinator.issue_stats:execute_coordinator_issue_stats` |
| gh-tool set-status / merge-pr | `commands.set_status:execute_set_status`, `commands.merge_pr:execute_merge_pr` |
| git-tool compact-diff | `commands.git_tool:execute_compact_diff` |
| config get | `commands.config:execute_config_get` |
| issue-timeline | `commands.issue_timeline:execute_issue_timeline` |
| vscodeclaude launch / status | `commands.coordinator.commands_vscodeclaude:execute_coordinator_vscodeclaude`, `…:execute_coordinator_vscodeclaude_status` |

Group texts, copied verbatim from today's code:
| group | required_debug | required_error |
|---|---|---|
| check | `Check subcommand required` | `Please specify a check subcommand (e.g., 'branch-status', 'file-size')` |
| gh-tool | `gh-tool subcommand required` | `Please specify a gh-tool subcommand (e.g., 'get-base-branch', 'define-labels', 'issue-stats', 'set-status', 'merge-pr', 'checkout-issue-branch')` |
| git-tool | `git-tool subcommand required` | `Please specify a git-tool subcommand (e.g., 'compact-diff')` |
| config | `None` | `Please specify a config subcommand (e.g., 'get')` |
| vscodeclaude | `vscodeclaude subcommand required` | `Please specify a subcommand (e.g., 'launch', 'status')` |

## HOW
- `pipeline.py` imports at its top only `OUTPUT, setup_logging` (`..utils.log_utils`) and
  `ENTRIES, CommandEntry, command_name, load` (`.registry`). `set_traffic_log_context`
  (`..mcp_workspace_github`, loads PyGithub) and `set_workflow` (`..llm.run_context`, runs `llm/__init__.py`)
  are imported inside the `if name:` branch, so top-level `--help` and no command never load them;
  `ensure_truststore` (`..utils.ssl_setup`) is imported right before its call, which still runs for every
  entry, help included (issue decision). `mcp-coder help` and `--help <cmd>` set a command name, so they still
  set the traffic-log context as today. Each function-local import carries `# noqa: PLC0415  # startup`.
  `main` imports the pipeline inside `main()` (`# noqa: PLC0415` with a short reason, as elsewhere in
  `main.py` today).
- `main.py` keeps `faulthandler.enable(...)` before its first relative import and keeps
  `from .. import __version__` at top level. Its other top-level imports: the parser modules (`create_parser`
  is unchanged), `.registry`. Remove the `noqa: C901` on `main`.
- `config.py`: delete `execute_config`; drop the `OUTPUT` import and the logger if they are now unused.
- `vulture_whitelist.py`: one entry per name used only through a string target (`execute_help`,
  `execute_coordinator`, `validate_init_args`, and the `execute_*` handlers vulture now reports), in the
  file's existing style, with a comment `# cli/registry.py string targets`.

## Tests (first)
- `tests/cli/test_registry.py`: every `handler` / `validate` target loads and is callable; the handler's
  parameters are `["args"]` and the validate hook's are `["args", "parser"]` (`inspect.signature`); groups have
  `handler is None` and a `required_error`; leaves have a handler; `command_name` cases (moved from
  `test_main.py::test_command_name`); `entry_for` returns the help entry for no command and the group entry for
  a group without subcommand.
- `tests/cli/test_pipeline.py`: `_resolve_log_level` (from `TestLogLevelResolution`: coordinator → INFO,
  others → OUTPUT, explicit wins); `TestDetailedLogFile` (moved, import from `mcp_coder.cli.pipeline`); group
  without subcommand → 1 and the exact error / debug / hint lines for each group (none for config's debug);
  `KeyboardInterrupt` → 1, `Exception` → 2; `args.help` with a command routes to help.
- `tests/cli/test_startup_imports.py` (guard): for `["--version"]`, `["--help"]` and
  `["check", "file-size", "--help"]`, a fresh interpreter (pattern: `TestFaulthandlerSafetyNet`) runs
  `main()` with that `sys.argv` in `try` / `except SystemExit` / `finally`, and prints the loaded
  `mcp_coder.*` module names as JSON on its last stdout line. Assert: no name starts with
  `mcp_coder.workflows.`; every name starting with `mcp_coder.cli.commands.` is that command's own module
  (`mcp_coder.cli.commands.check_file_sizes` for the third case; none for the first two).
- Repoint patches:
  - the 23 `patch("mcp_coder.cli.main.execute_*")` sites → the command module that defines the handler
    (e.g. `mcp_coder.cli.commands.verify.execute_verify`; coordinator tests → `…coordinator.commands.execute_coordinator_test` / `_run`);
  - `mcp_coder.cli.main.setup_logging` → `mcp_coder.cli.pipeline.setup_logging` (top-level import there);
  - the lazily imported names are not attributes of `pipeline`, so patch them at their source module (the
    function-local `from … import` reads the patched attribute at call time):
    `mcp_coder.cli.main.ensure_truststore` → `mcp_coder.utils.ssl_setup.ensure_truststore`,
    `mcp_coder.cli.main.set_traffic_log_context` → `mcp_coder.mcp_workspace_github.set_traffic_log_context`,
    `mcp_coder.cli.main.set_workflow` → `mcp_coder.llm.run_context.set_workflow`;
  - `mcp_coder.cli.main.get_help_text` → `mcp_coder.cli.help.get_help_text`;
  - patches of `mcp_coder.cli.main.create_parser` keep working in this step.
- `tests/cli/commands/test_gh_tool_merge_pr.py::test_main_dispatches`: replace `_handle_gh_tool_command(args)`
  with `run_command(ENTRIES["gh-tool merge-pr"], args)` from the pipeline (patch
  `mcp_coder.cli.pipeline.setup_logging` and `mcp_coder.utils.ssl_setup.ensure_truststore`).
- Delete tests of `execute_config`; the config group message is covered in `test_pipeline.py`.
- Tests that filter caplog by the `mcp_coder.cli.main` logger now use `mcp_coder.cli.pipeline`.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7 only: write the registry,
> pipeline and guard tests first, then add the handler / log-level / validate / group-message fields and
> `load` / `command_name` / `entry_for` to `cli/registry.py`, `execute_help` to `cli/help.py`,
> `validate_init_args` to `cli/commands/init.py`, create `cli/pipeline.py`, slim `cli/main.py` to
> parse → lookup → validate → lazy `pipeline.run_command`, delete `execute_config`, repoint the test patches
> and whitelist the string targets for vulture. Output, log texts and exit codes stay identical.
> If the guard test shows a `mcp_coder.workflows.*` module loaded by `--help` through the pipeline's own
> imports, write one line to `pr_info/.blocked.txt` naming the import chain and stop.
