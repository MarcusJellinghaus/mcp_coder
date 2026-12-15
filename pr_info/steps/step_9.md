# Step 9 — `build_parser` and two-pass parsing (configure functions still in the parser files)

## Goal
The parser is built from the registry. Each leaf's arguments come from a `configure_<name>(parser)` function
named in its entry; only the invoked command's function runs. The functions stay in the four parser files in
this step (cheap modules), so the step can be verified before step 10 moves them.

## WHERE
- `src/mcp_coder/cli/registry.py`: fields `configure`, `wide_help`, `subcommands_help`, `metavar`
- `src/mcp_coder/cli/main.py`: `build_parser`, `create_parser`, `_parse_args`, `main`
- `src/mcp_coder/cli/parsers.py`, `workflow_parsers.py`, `interactive_parsers.py`, `gh_parsers.py`:
  `add_*_parser(subparsers)` → `configure_<name>(parser)`
- Tests: `tests/cli/test_main.py`, `tests/cli/test_registry.py`, `test_check_branch_status_exit_code.py`,
  `test_check_branch_status_pr_waiting.py`

## WHAT
```python
# registry.py — new CommandEntry fields
    configure: str | None = None        # leaves: "module:configure_<name>"; None for help and groups
    wide_help: bool = True              # leaves: formatter_class=WideHelpFormatter; False → argparse default
    subcommands_help: str | None = None # groups: help= of their add_subparsers(...)
    metavar: str = "SUBCOMMAND"         # groups: metavar of their add_subparsers(...)

# main.py
def build_parser(selected: frozenset[str] | None = None) -> argparse.ArgumentParser
    # None = configure every leaf (full parser); otherwise only the named leaves
def create_parser() -> argparse.ArgumentParser          # return build_parser(None)
def _parse_args(argv: list[str] | None = None) -> tuple[argparse.ArgumentParser, argparse.Namespace]
```
Configure functions (signature `configure_<snake>(parser: argparse.ArgumentParser) -> None`): body = today's
argument definitions; `description=` / `epilog=` move from `add_parser(...)` into the body as
`parser.description = …` / `parser.epilog = …`. The group functions are split per leaf:
`configure_check_branch_status`, `configure_check_file_size`, `configure_get_base_branch`,
`configure_define_labels`, `configure_issue_stats`, `configure_checkout_issue_branch`, `configure_set_status`,
`configure_merge_pr`, `configure_compact_diff`, `configure_config_get`, `configure_vscodeclaude_launch`,
`configure_vscodeclaude_status`; the rest map 1:1 (`configure_init`, `configure_install`, `configure_setup`,
`configure_verify`, `configure_prompt`, `configure_commit`, `configure_implement`, `configure_icoder`,
`configure_hub`, `configure_rebase`, `configure_create_plan`, `configure_review_plan`,
`configure_review_implementation`, `configure_create_pr`, `configure_fix_conflict`, `configure_fix_ci`,
`configure_coordinator`, `configure_issue_timeline`).

## ALGORITHM
```
build_parser(selected):
    parser = HelpHintArgumentParser(prog="mcp-coder", ...)   # today's top level: --help/-h, --version, --log-level
    top = parser.add_subparsers(dest="command", help="Available commands", metavar="COMMAND"); owners = {"": top}
    for e in COMMANDS:
        group, _, leaf = e.name.rpartition(" ")              # "gh-tool merge-pr" → ("gh-tool", "merge-pr")
        if e.kind == "group":
            g = owners[group].add_parser(leaf, help=e.summary)
            owners[e.name] = g.add_subparsers(dest=e.name.replace("-", "_") + "_subcommand", help=e.subcommands_help, metavar=e.metavar); continue
        chosen = selected is None or e.name in selected
        kwargs = {"help": argparse.SUPPRESS if e.hidden else e.summary, "add_help": chosen}
        if e.wide_help: kwargs["formatter_class"] = WideHelpFormatter
        sub = owners[group].add_parser(leaf, **kwargs)
        if chosen and e.configure: load(e.configure)(sub)

_parse_args(argv):
    args, _ = build_parser(frozenset()).parse_known_args(argv)        # pass 1: command name only
    name = command_name(args)
    parser = build_parser(frozenset({name}) if name else frozenset())
    return parser, parser.parse_args(argv)                             # pass 2: full validation, -h, exit 2

main(): UTF-8 → parser, args = _parse_args() → entry_for → validate(args, parser) → lazy pipeline.run_command
```
Pass 2 always runs, so unknown options are still rejected (exit 2) for groups, `help` and no command.

## DATA
- `wide_help=False`: `help`, `vscodeclaude status` (today they have no `formatter_class`). Group parsers
  always use the default formatter and `add_help=True`.
- `subcommands_help`: `check` "Available check commands", `gh-tool` "Available GitHub tool commands",
  `git-tool` "Available Git tool commands", `config` "Available config commands",
  `vscodeclaude` "VSCodeClaude commands". `metavar` is `SUBCOMMAND` for all five.
- `configure` targets: `mcp_coder.cli.parsers:configure_…`, `…workflow_parsers:configure_…`,
  `…interactive_parsers:configure_…`, `…gh_parsers:configure_…` (wherever the function lives in this step).

## HOW
- `main.py` imports `HelpHintArgumentParser`, `WideHelpFormatter` from `.help` and `COMMANDS`, `command_name`,
  `entry_for`, `load` from `.registry`; it no longer imports the parser files. Top-level options keep today's
  definitions verbatim.
- `parsers.py`'s check validators `_validate_ci_timeout`, `_validate_fix`, `_validate_pr_timeout` stay next to
  `configure_check_branch_status`.

## Tests (first)
- `tests/cli/test_main.py`, new `TestTwoPassParsing`:
  - `_parse_args(["create-plan", "5"])` gives `issue_number == 5`;
  - `create-plan --help` prints the configured options (`issue_number`, `--project-dir`) and exits 0;
  - `create-plan` without `issue_number` exits 2;
  - `gh-tool merge-pr 7` sets `gh_tool_subcommand == "merge-pr"`;
  - `check --bogus` and `--bogus` exit 2;
  - `--help create-plan 5` sets `args.help`;
  - a non-selected leaf in `build_parser(frozenset())` has no `-h` option.
- `tests/cli/test_registry.py`: every `configure` target loads and takes `["parser"]`; leaves except `help`
  have one; groups have `subcommands_help`.
- The 4 `tests/cli/test_main.py` tests patching `mcp_coder.cli.main.create_parser` now patch
  `mcp_coder.cli.main._parse_args` with `return_value=(MagicMock(), <Namespace>)`.
- `test_check_branch_status_exit_code.py` / `_pr_waiting.py`: replace the hand-built parser with `add_check_parsers`
  by `create_parser()` from `mcp_coder.cli.main`.
- Unchanged and must pass: `tests/cli/test_help_anti_drift.py`, `tests/docs/test_cli_reference.py`,
  `tests/cli/test_parsers.py`, `tests/icoder/test_cli_icoder_parser.py` (all through `create_parser()`),
  the guard test from step 7.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`. Implement step 9 only: write the two-pass and
> registry tests first; then turn each `add_*_parser(subparsers)` into `configure_<name>(parser)` in place
> (the `subparsers.add_parser(...)` call and the group / subparsers creation move into `build_parser`), add the
> `configure` / `wide_help` / `subcommands_help` / `metavar` registry fields, and implement `build_parser`,
> `create_parser` and `_parse_args` in `cli/main.py`. Every `--help` text, option order, error message and exit
> code stays identical; `tests/docs/test_cli_reference.py` and `tests/cli/test_help_anti_drift.py` must pass
> unchanged.
