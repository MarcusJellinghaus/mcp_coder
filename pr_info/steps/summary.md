# #1766 — CLI command registry: lazy dispatch, parsers next to their commands, shared context

## Goal

- Every command is registered in **one** registry entry plus its own module, and only its own modules load.
  `mcp-coder --version`, `--help` and a light command (`check file-size --help`) import no
  `mcp_coder.cli.commands.*` module but their own and no `mcp_coder.workflows.*` module.
- Each command's arguments live next to its handler (a `configure_<name>(parser)` function in the command module).
- Logging setup, traffic-log context, the Jenkins JSONL log, truststore and the error boundaries are handled once.
- `main`, `execute_prompt` and `execute_icoder` reach C901 ≤ 15; their `noqa: C901` go.
- **No CLI interface change:** command names, flags, defaults, help texts, option order in `--help`,
  exit codes and output text stay identical. `docs/cli-reference.md` is unchanged.

Refactoring rules: `.claude/knowledge_base/refactoring_principles.md`. Extra allowed edits named by the
issue: `add_*_parser(subparsers)` becomes `configure_<name>(parser)` (the `subparsers.add_parser(...)` call
moves into the parser builder); the new `execute_coordinator` and `validate_init_args` functions; handlers of
the 7 workflow commands take `(args, ctx)`.

## Architecture / design changes

### Before

```
cli/main.py              imports all 27 execute_* at module level, create_parser(), elif chain,
                         5 _handle_*_command group routers, _INFO_COMMANDS, _command_name, logging setup
cli/command_catalog.py   COMMAND_DESCRIPTIONS, COMMAND_CATEGORIES
cli/parsers.py, workflow_parsers.py, interactive_parsers.py, gh_parsers.py   add_*_parser(subparsers)
cli/commands/__init__.py, commands/coordinator/__init__.py                   eager re-exports
cli/commands/<cmd>.py    execute_*(args): each workflow command repeats ~25 lines of resolution
                         and an ~18-line except boundary
```

### After

```
cli/main.py        UTF-8 streams, faulthandler, build_parser(), _parse_args() (two passes),
                   registry lookup, validate hook, lazy `from . import pipeline`
cli/registry.py    CommandEntry dataclass, COMMANDS (ordered as today's parser), ENTRIES,
                   HELP_CATEGORIES, command_name(args), entry_for(args), load("mod:fn")
                   — data only, cheap to import
cli/help.py        get_help_text(), execute_help(), HelpHintArgumentParser, WideHelpFormatter
cli/pipeline.py    run_command(entry, args): log level, args.log_level rewrite, traffic-log context,
                   set_workflow, _detailed_log_file + setup_logging, ensure_truststore, group
                   "subcommand required", handler dispatch, CLI boundary (KeyboardInterrupt → 1,
                   Exception → 2), workflow boundary for entries with a context
cli/context.py     CommandContext (frozen dataclass), resolve_workflow_context(),
                   resolve_fix_conflict_context() — imported only lazily by pipeline
cli/set_status_epilog.py   format_status_labels(), build_set_status_epilog() (light)
cli/shared_args.py         unchanged helpers + add_auto_merge_arg
cli/commands/<cmd>.py      configure_<name>(parser) + execute_*(args) or execute_*(args, ctx)
```

### Patterns

- **Command registry with lazy loading** (pip's `commands_dict`): entries hold string targets
  `"module:function"`; `registry.load()` does `getattr(importlib.import_module(mod), fn)` on every call, so
  `patch("mcp_coder.cli.commands.<mod>.<fn>")` takes effect.
- **A command owns its arguments** (Django `add_arguments` + `handle`): `configure_<name>(parser)` sits in
  the command module and keeps calling the `shared_args` helpers in place (option order unchanged).
- **One parser builder, two passes:** `build_parser(selected)` walks `COMMANDS` in order. It creates every
  group / leaf subparser with the registry's help text and formatter and calls `configure` (and adds
  `-h`) only for the selected leaves. Pass 1: nothing selected, `parse_known_args` → command name.
  Pass 2: that command selected, `parse_args`. `create_parser()` = `build_parser(None)` (all selected),
  kept in `cli/main.py` for tests and docs.
- **One run pipeline:** today's `main()` work moves into `pipeline.run_command` unchanged in order.
  `main` imports the pipeline lazily, so `--version` and `<cmd> --help` (which exit inside `parse_args`)
  never load it. The pipeline itself imports `mcp_workspace_github` (PyGithub) and `llm.run_context` only
  inside its `if name:` branch, i.e. when a command was given: top-level `--help` and no command skip them.
  `mcp-coder help` and `--help <cmd>` set a command name and keep setting the traffic-log context as today, so
  they load them. `utils.ssl_setup` is imported right before `ensure_truststore()`, which runs for every entry,
  help included (issue decision).
- **Shared context:** entries with `context="workflow"` or `"fix-conflict"` get their `CommandContext`
  resolved by the pipeline in today's per-command order, and one workflow boundary
  (`ValueError` → `Invalid project directory: …`, `KeyboardInterrupt` → `Operation cancelled by user.`,
  `Exception` → `Unexpected error in <cmd> command` with traceback; all exit 1). The pipeline never catches
  `BaseException`. `context.py` imports `workflows.utils` / `cli.utils` at its top, but the pipeline imports
  `context` only inside the workflow path, so `--help` stays light.

### KISS decisions (agreed in the issue discussion)

- Registry fields are added by the step that first uses them (no unused fields).
- `CommandEntry` is one dataclass, `kind` = `"leaf"` / `"group"`. Groups have no handler and carry their
  "subcommand required" error text verbatim plus an optional DEBUG text. The hint line
  `Try 'mcp-coder <group> --help' for more information.` is the same for all groups and is built from the name.
- Traffic-log context, `set_workflow` and the Jenkins log file use `registry.command_name(args)` exactly as
  today's `_command_name` (set iff `args.command` is set). The log level comes from the parsed command's entry
  (coordinator: INFO). `args.help` routes to the hidden `help` entry's handler inside the pipeline. This
  reproduces today's behaviour for `help`, `--help` and `--help <cmd>`.
- Context resolution: two straight-line functions (`resolve_workflow_context`, `resolve_fix_conflict_context`),
  not a spec interpreter. The registry declares the resolver (`context=`) and `auto_merge=True` where resolved.
- The boundary kind follows from `entry.context` (no extra field).
- `SUPPORTED_PROVIDERS` moves to `mcp_coder/constants.py` (importing anything under `mcp_coder.llm` runs
  `llm/__init__.py` → `llm.interface`).
- `prompt` / `icoder` keep their own resolution order and boundaries; they share one helper
  `resolve_existing_project_dir()` in `cli/utils.py` and reach C901 ≤ 15 by extract-function.
- Logger *names* of moved log calls follow their new module (pipeline / context / coordinator); message
  texts and levels stay identical.

## Files

### Created
- `src/mcp_coder/cli/registry.py`
- `src/mcp_coder/cli/help.py`
- `src/mcp_coder/cli/pipeline.py`
- `src/mcp_coder/cli/context.py`
- `src/mcp_coder/cli/set_status_epilog.py`
- `tests/cli/test_registry.py`, `tests/cli/test_pipeline.py`, `tests/cli/test_context.py`,
  `tests/cli/test_startup_imports.py`, `tests/cli/test_help.py` (from `tests/cli/commands/test_help.py`),
  `tests/cli/test_set_status_epilog.py`, `tests/test_constants.py` (if not present)
- `pr_info/startup_measurements.md` (step 1, before numbers) → moved in step 16 to
  `docs/architecture/cli_startup.md` with the after numbers. It has to live outside `pr_info/` because the
  PR summary is generated from the branch diff, which excludes `pr_info/`.

### Deleted
- `src/mcp_coder/cli/command_catalog.py`, `src/mcp_coder/cli/commands/help.py`
- `src/mcp_coder/cli/parsers.py`, `workflow_parsers.py`, `interactive_parsers.py`, `gh_parsers.py`
- `tests/cli/commands/test_help.py` (moved)
- `tests/cli/test_parsers.py`, `test_workflow_parsers.py`, `test_interactive_parsers.py`, `test_gh_parsers.py`
  (step 10: tests moved to the command modules' test files, `create_parser` tests to `tests/cli/test_main.py`)

### Modified (source)
- `src/mcp_coder/cli/main.py`, `cli/shared_args.py`, `cli/utils.py`
- `src/mcp_coder/cli/commands/__init__.py`, `commands/coordinator/__init__.py` (emptied)
- `src/mcp_coder/cli/commands/coordinator/commands.py` (`execute_coordinator`, `configure_coordinator`)
- `src/mcp_coder/cli/commands/config.py` (`execute_config` removed), `commands/init.py` (`validate_init_args`)
- `src/mcp_coder/cli/commands/set_status.py` (epilog moved out)
- every command module that receives a `configure_*` function: `init`, `install`, `setup`, `verify`,
  `prompt`, `commit`, `implement`, `icoder`, `hub`, `rebase`, `create_plan`, `review`, `create_pr`,
  `fix_conflict`, `fix_ci`, `check_branch_status`, `check_file_sizes`, `gh_tool`, `define_labels`,
  `set_status`, `merge_pr`, `git_tool`, `config`, `issue_timeline`, `coordinator/commands.py`,
  `coordinator/issue_stats.py`, `coordinator/commands_vscodeclaude.py`
- workflow handlers taking `(args, ctx)`: `create_plan`, `create_pr`, `fix_ci`, `fix_conflict`, `implement`, `review`
- `src/mcp_coder/cli/commands/prompt.py`, `commands/icoder.py` (C901 ≤ 15)
- `src/mcp_coder/constants.py`, `llm/types.py`, `llm/interface.py`, `llm/session/resolver.py`
- `vulture_whitelist.py`, `docs/architecture/architecture.md` (links `cli_startup.md`),
  `src/mcp_coder/cli/__init__.py` (docstring)

### Modified (tests, main ones)
- `tests/cli/test_main.py`, `test_main_coordinator.py`, `test_help_anti_drift.py`, `test_parsers.py`
- `tests/docs/test_cli_reference.py`, `tests/test_module_exports.py`, `tests/llm/test_types.py`
- `tests/cli/commands/`: `conftest.py`, `test_check_file_sizes.py`, `test_install.py`,
  `test_setup_command.py`, `test_verify.py`, `test_set_status.py`, `test_gh_tool_merge_pr.py`,
  `test_check_branch_status_exit_code.py`, `test_check_branch_status_pr_waiting.py`, workflow-command tests
- `tests/cli/commands/coordinator/` (8 files importing from the package), `tests/icoder/test_cli_icoder_parser.py`
- `tests/integration/test_mcp_config_integration.py` (step 12: `execute_implement(args, ctx)`)
- Command-module test files that receive the argument tests from `tests/cli/test_parsers.py`,
  `test_workflow_parsers.py`, `test_interactive_parsers.py`, `test_gh_parsers.py` (step 10)

## Steps

| # | Step | Commit |
|---|---|---|
| 1 | Baseline startup measurement | `pr_info/startup_measurements.md` |
| 2 | Set-status epilog to a light module | pure move |
| 3 | `SUPPORTED_PROVIDERS` to `mcp_coder/constants.py` | pure move |
| 4 | Empty the `cli.commands` / `coordinator` package `__init__`s | imports only |
| 5 | `execute_coordinator` in `coordinator/commands.py` | routing function |
| 6 | Registry replaces `command_catalog`; `get_help_text` to `cli/help.py` | data + help |
| 7 | Pipeline and lazy dispatch; guard test | `main()` slim |
| 8 | `HelpHintArgumentParser` / `WideHelpFormatter` to `cli/help.py`; `add_auto_merge_arg` to `shared_args` | pure move |
| 9 | `build_parser` + two-pass parsing; `configure_*` functions (still in parser files) | parser builder |
| 10 | Move `configure_*` into the command modules; delete the four parser files | pure move |
| 11 | `CommandContext` + workflow boundary; create-plan as the pilot | shared context |
| 12 | create-pr, fix-ci, implement, review-* on the shared context (+ `--auto-merge`) | shared context |
| 13 | fix-conflict on the shared context | shared context |
| 14 | Shared project-dir helper; `execute_prompt` C901 ≤ 15 | extract function |
| 15 | `execute_icoder` C901 ≤ 15 | extract function |
| 16 | Architecture docs + after measurement (to `docs/architecture/cli_startup.md`) | docs |
