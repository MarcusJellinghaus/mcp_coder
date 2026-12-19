# Step 8 — CLI command, registry and CLI reference

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> Write the tests first, then the code and the CLI reference entry. The
> registry summary and the CLI reference table text must be identical.
> One commit for this step.

## WHERE

- `src/mcp_coder/cli/commands/analyse_issue.py` — new.
- `src/mcp_coder/cli/registry.py` — `COMMANDS` entry (before `create-plan`) and
  `HELP_CATEGORIES` ("BACKGROUND DEVELOPMENT", first name).
- `docs/cli-reference.md` — table row in "Background development" (first row)
  and a `### analyse-issue` section before `### create-plan`.
- `tests/cli/commands/test_analyse_issue.py` — new.
- `tests/cli/test_registry.py` — add `"analyse-issue"` to the workflow-context names.
- `tests/cli/test_help.py` — add `"analyse-issue"` to the expected list, count 31 → 32
  (and to any order assertion for BACKGROUND DEVELOPMENT).
- `tests/cli/test_pipeline.py` — add
  `("analyse-issue", "analyse_issue.execute_analyse_issue", False)` to the
  converted-commands parametrization.

## WHAT

```python
# registry.py
CommandEntry(
    "analyse-issue",
    "Analyse a GitHub issue and rewrite its body in the review layout",
    handler=f"{_CMD}.analyse_issue:execute_analyse_issue",
    configure=f"{_CMD}.analyse_issue:configure_analyse_issue",
    context="workflow",
)

# cli/commands/analyse_issue.py
def execute_analyse_issue(args: argparse.Namespace, ctx: "CommandContext") -> int
def configure_analyse_issue(parser: argparse.ArgumentParser) -> None
```

## HOW

- `configure_analyse_issue`: positional `issue_number` (`int`), then
  `add_project_dir_arg`, `add_llm_method_arg`, `add_mcp_config_arg`,
  `add_settings_arg` (from `..shared_args`). No `--update-issue-labels` /
  `--post-issue-comments` flags: `resolve_issue_interaction_flags` then reads
  only the repo config. Epilog: "Needs issue labels and comments switched on
  for the repository in config.toml."
- `execute_analyse_issue`: refuse before anything else, then call the entry.

## ALGORITHM

```python
if not (ctx.update_issue_labels and ctx.post_issue_comments):
    logger.error("analyse-issue needs update_issue_labels and post_issue_comments "
                 "on for this repository ([coordinator.repos.*] in config.toml)")
    return 1
return run_analyse_issue_workflow(args.issue_number, ctx.project_dir, ctx.provider,
                                  ctx.mcp_config, ctx.settings_file)
```

## CLI reference section (content)

- One sentence: analyses the issue, rewrites its body in the epic's layout and
  sets `status-11q:issue-your-turn`; run by hand.
- Usage block `mcp-coder analyse-issue ISSUE_NUMBER [OPTIONS]`.
- Accepted statuses, exit codes (0 also when nothing was written because the
  body changed, the issue was closed or its status changed), the config
  requirement, the clean tree is not required, link to
  `processes-prompts/processes/11-automated-issue-analysis.md` (created in
  step 9; write the link now).
- Examples: `mcp-coder analyse-issue 123`, `mcp-coder analyse-issue 123 --project-dir /path/to/project`.
- Mention only flags the command has (`tests/docs/test_cli_reference.py`).

## DATA

- Exit code 1 on refusal; otherwise the entry function's code.

## Tests (write first)

- Flags off (either one) → 1, entry not called.
- Flags on → entry called with the issue number and context values; its rc returned.
- Parser: `analyse-issue 5` parses `issue_number == 5`; no
  `--update-issue-labels` option.
- Registry, help and pipeline tests updated as listed above.
