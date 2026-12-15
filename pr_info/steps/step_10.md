# Step 10 — Move the `configure_*` functions into the command modules (pure move)

## Goal
Each command's arguments live next to its handler. The four parser files disappear.

## WHERE
Use `move_symbol` for each function; afterwards update the registry `configure` targets.

| function(s) | destination |
|---|---|
| `configure_init` | `cli/commands/init.py` |
| `configure_install` | `cli/commands/install.py` |
| `configure_setup` | `cli/commands/setup.py` |
| `configure_verify` | `cli/commands/verify.py` |
| `configure_prompt` | `cli/commands/prompt.py` |
| `configure_commit` | `cli/commands/commit.py` |
| `configure_implement` | `cli/commands/implement.py` |
| `configure_icoder` | `cli/commands/icoder.py` |
| `configure_hub` | `cli/commands/hub.py` |
| `configure_rebase` | `cli/commands/rebase.py` |
| `configure_create_plan` | `cli/commands/create_plan.py` |
| `configure_review_plan`, `configure_review_implementation` | `cli/commands/review.py` |
| `configure_create_pr` | `cli/commands/create_pr.py` |
| `configure_fix_conflict` | `cli/commands/fix_conflict.py` |
| `configure_fix_ci` | `cli/commands/fix_ci.py` |
| `configure_coordinator` | `cli/commands/coordinator/commands.py` |
| `configure_check_branch_status` + `_validate_ci_timeout`, `_validate_fix`, `_validate_pr_timeout` | `cli/commands/check_branch_status.py` |
| `configure_check_file_size` | `cli/commands/check_file_sizes.py` |
| `configure_get_base_branch`, `configure_checkout_issue_branch` | `cli/commands/gh_tool.py` |
| `configure_define_labels` | `cli/commands/define_labels.py` |
| `configure_issue_stats` | `cli/commands/coordinator/issue_stats.py` |
| `configure_set_status` | `cli/commands/set_status.py` |
| `configure_merge_pr` | `cli/commands/merge_pr.py` |
| `configure_compact_diff` | `cli/commands/git_tool.py` |
| `configure_config_get` | `cli/commands/config.py` |
| `configure_issue_timeline` | `cli/commands/issue_timeline.py` |
| `configure_vscodeclaude_launch`, `configure_vscodeclaude_status` | `cli/commands/coordinator/commands_vscodeclaude.py` |

Then delete `cli/parsers.py`, `cli/workflow_parsers.py`, `cli/interactive_parsers.py`, `cli/gh_parsers.py`,
and their test files `tests/cli/test_parsers.py`, `test_workflow_parsers.py`, `test_interactive_parsers.py`,
`test_gh_parsers.py` once their tests have moved (see Tests).

## WHAT
Function bodies unchanged. Imports they need come along: `shared_args` helpers, `argparse`,
`positive_int` (`utils.argparse_types`), `CI_MAX_FIX_ATTEMPTS` (`workflow_steps.constants`),
`build_set_status_epilog` (`cli.set_status_epilog`), `sys` / `Path` for install.

## HOW
- Registry: every `configure` target now names the command module, e.g.
  `"mcp_coder.cli.commands.create_plan:configure_create_plan"`.
- `vulture_whitelist.py`: add the `configure_*` names (string targets only), same comment as step 7.
- If a destination module crosses the file-size limit, add it to `.large-files-allowlist` (an allowed edit
  of a pure move).

## Tests (first)
- Move the argument tests out of `tests/cli/test_parsers.py`, `tests/cli/test_workflow_parsers.py`,
  `tests/cli/test_interactive_parsers.py` and `tests/cli/test_gh_parsers.py`. Each test goes to the test file
  of the command module that now owns its `configure_*` function, following the table above (e.g. create-plan
  arguments → `tests/cli/commands/test_create_plan.py`, `gh-tool set-status` → `tests/cli/commands/test_set_status.py`,
  coordinator → `tests/cli/commands/coordinator/test_commands.py`). Tests of `create_parser` / the parser
  tree as a whole go to `tests/cli/test_main.py`. Tests keep parsing through `create_parser()` (the
  full parser), so the moved test bodies don't change; move fixtures and helpers they need with them. Then delete the four
  old test files. Check the test count before and after: none lost.
- Search `tests/` for `cli.parsers`, `cli.workflow_parsers`, `cli.interactive_parsers`, `cli.gh_parsers`
  (imports and patch strings) and repoint each.
- Guard test (`tests/cli/test_startup_imports.py`) now sees `mcp_coder.cli.commands.check_file_sizes` for
  `check file-size --help`, which it allows; `--version` and `--help` load no command module.
- `tests/cli/test_registry.py` target test covers the new targets.

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_10.md`. Implement step 10 only: move every
> `configure_*` function (and the three check-branch-status validators) into the command module listed in the
> table with the `move_symbol` tool, update the registry `configure` targets and the vulture whitelist, delete
> the four parser files, move the tests of `tests/cli/test_parsers.py`, `test_workflow_parsers.py`,
> `test_interactive_parsers.py` and `test_gh_parsers.py` to the owning command modules' test files
> (`create_parser` tests to `tests/cli/test_main.py`) and delete those four test files, and repoint any
> test reference. Pure move per
> `.claude/knowledge_base/refactoring_principles.md`; all `--help` output unchanged. If the guard test fails
> because a light command's own module imports `mcp_coder.workflows`, write one line to
> `pr_info/.blocked.txt` naming the module and stop.
