"""Registry of every CLI command: display name, summary, kind and help category.

Data only and cheap to import: this module imports nothing but the stdlib, so
``mcp-coder --help`` and the parser builder can read it without loading any
command module. Both the categorized help overview (``cli/help.py``) and the
individual subparsers read their texts from here, so a command's description
cannot drift between the two.
"""

from __future__ import annotations

import argparse
import importlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

_CMD = "mcp_coder.cli.commands"
_COORD = f"{_CMD}.coordinator"


@dataclass(frozen=True)
class CommandEntry:  # pylint: disable=too-many-instance-attributes
    """One CLI command or command group.

    Attributes:
        name: Display name, e.g. ``"create-plan"``, ``"gh-tool merge-pr"`` or
            ``"check"``.
        summary: For a leaf, its ``help=`` text and overview description; for a
            group, the group's ``help=`` text.
        kind: ``"leaf"`` for a runnable command, ``"group"`` for a node that
            only holds subcommands.
        hidden: True only for the ``help`` command, which is not listed.
        handler: ``"module:function"`` target run with ``(args)``, or with
            ``(args, ctx)`` when ``context`` is set; None for groups.
        log_level: Default log level when ``--log-level`` is not given.
        validate: ``"module:function"`` target run with ``(args, parser)``
            right after parsing, before any logging; None for most commands.
        required_error: Groups only: the error logged when no subcommand was
            given.
        required_debug: Groups only: the DEBUG line logged before that error,
            if any.
        configure: Leaves only: ``"module:function"`` target run with the
            leaf's ``(parser)`` to add its arguments; None for ``help`` and
            groups.
        wide_help: Leaves only: True gives the subparser
            ``formatter_class=WideHelpFormatter``, False argparse's default.
        subcommands_help: Groups only: ``help=`` of the group's subcommand list.
        metavar: Groups only: ``metavar=`` of the group's subcommand list.
        context: ``"workflow"``: the pipeline resolves a ``CommandContext``
            with ``resolve_workflow_context`` and runs resolution and handler
            inside the workflow error boundary; ``"fix-conflict"``: the same,
            with ``resolve_fix_conflict_context``; None: the handler gets
            ``(args)`` only.
        auto_merge: ``"workflow"`` entries only: True resolves
            ``--auto-merge`` into ``ctx.auto_merge``.
    """

    name: str
    summary: str
    kind: Literal["leaf", "group"] = "leaf"
    hidden: bool = False
    handler: str | None = None
    log_level: str = "OUTPUT"
    validate: str | None = None
    required_error: str | None = None
    required_debug: str | None = None
    configure: str | None = None
    wide_help: bool = True
    subcommands_help: str | None = None
    metavar: str = "SUBCOMMAND"
    context: Literal["workflow", "fix-conflict"] | None = None
    auto_merge: bool = False


# Order matches the order in which the parser adds the subparsers; a group comes
# before its leaves.
COMMANDS: tuple[CommandEntry, ...] = (
    CommandEntry(
        "help",
        "",
        hidden=True,
        handler="mcp_coder.cli.help:execute_help",
        wide_help=False,
    ),
    CommandEntry(
        "init",
        "Initialize project: create config, deploy Claude skills and agents,"
        " write .mcp-file-access",
        handler=f"{_CMD}.init:execute_init",
        validate=f"{_CMD}.init:validate_init_args",
        configure=f"{_CMD}.init:configure_init",
    ),
    CommandEntry(
        "install",
        "Install mcp-coder into a target environment",
        handler=f"{_CMD}.install:execute_install",
        configure=f"{_CMD}.install:configure_install",
    ),
    CommandEntry(
        "setup",
        "Set up the project as declared in [tool.mcp-coder.setup]",
        handler=f"{_CMD}.setup:execute_setup",
        configure=f"{_CMD}.setup:configure_setup",
    ),
    CommandEntry(
        "verify",
        "Check config, git, GitHub, Jenkins, Claude CLI, LLM provider and MCP servers",
        handler=f"{_CMD}.verify.command:execute_verify",
        configure=f"{_CMD}.verify.command:configure_verify",
    ),
    CommandEntry(
        "prompt",
        "Send prompt to configured LLM",
        handler=f"{_CMD}.prompt:execute_prompt",
        configure=f"{_CMD}.prompt:configure_prompt",
    ),
    CommandEntry(
        "commit",
        "Auto-generate commit message using LLM",
        handler=f"{_CMD}.commit:execute_commit_auto",
        configure=f"{_CMD}.commit:configure_commit",
    ),
    CommandEntry(
        "implement",
        "Execute implementation workflow",
        handler=f"{_CMD}.implement:execute_implement",
        configure=f"{_CMD}.implement:configure_implement",
        context="workflow",
    ),
    CommandEntry(
        "icoder",
        "Interactive terminal chat for LLM-assisted coding",
        handler=f"{_CMD}.icoder:execute_icoder",
        configure=f"{_CMD}.icoder:configure_icoder",
    ),
    CommandEntry(
        "hub",
        "Open the hub window over all configured repos",
        handler=f"{_CMD}.hub:execute_hub",
        configure=f"{_CMD}.hub:configure_hub",
    ),
    CommandEntry(
        "rebase",
        "Automatically rebase the current branch onto its base branch",
        handler=f"{_CMD}.rebase:execute_rebase",
        configure=f"{_CMD}.rebase:configure_rebase",
    ),
    CommandEntry(
        "analyse-issue",
        "Analyse a GitHub issue and rewrite its body in the review layout",
        handler=f"{_CMD}.analyse_issue:execute_analyse_issue",
        configure=f"{_CMD}.analyse_issue:configure_analyse_issue",
        context="workflow",
    ),
    CommandEntry(
        "create-plan",
        "Generate implementation plan for a GitHub issue",
        handler=f"{_CMD}.create_plan:execute_create_plan",
        configure=f"{_CMD}.create_plan:configure_create_plan",
        context="workflow",
    ),
    CommandEntry(
        "review-plan",
        "Run automated review of an implementation plan",
        handler=f"{_CMD}.review:execute_review_plan",
        configure=f"{_CMD}.review:configure_review_plan",
        context="workflow",
    ),
    CommandEntry(
        "review-implementation",
        "Run automated review of an implementation",
        handler=f"{_CMD}.review:execute_review_implementation",
        configure=f"{_CMD}.review:configure_review_implementation",
        context="workflow",
    ),
    CommandEntry(
        "create-pr",
        "Create pull request with AI-generated summary",
        handler=f"{_CMD}.create_pr:execute_create_pr",
        configure=f"{_CMD}.create_pr:configure_create_pr",
        context="workflow",
        auto_merge=True,
    ),
    CommandEntry(
        "fix-conflict",
        "Rebase onto base branch to resolve a merge conflict",
        handler=f"{_CMD}.fix_conflict:execute_fix_conflict",
        configure=f"{_CMD}.fix_conflict:configure_fix_conflict",
        context="fix-conflict",
    ),
    CommandEntry(
        "fix-ci",
        "Run the CI auto-fix loop to resolve a failing PR",
        handler=f"{_CMD}.fix_ci:execute_fix_ci",
        configure=f"{_CMD}.fix_ci:configure_fix_ci",
        context="workflow",
        auto_merge=True,
    ),
    CommandEntry(
        "coordinator",
        "Monitor GitHub issues and dispatch automated workflows",
        handler=f"{_COORD}.commands:execute_coordinator",
        log_level="INFO",
        configure=f"{_COORD}.commands:configure_coordinator",
    ),
    CommandEntry(
        "watch",
        "Watch issues' builds and labels until something needs a look",
        handler=f"{_CMD}.watch:execute_watch",
        validate=f"{_CMD}.watch:validate_watch",
        configure=f"{_CMD}.watch:configure_watch",
    ),
    CommandEntry(
        "check",
        "Check commands for branch and code status verification",
        kind="group",
        required_error=(
            "Please specify a check subcommand (e.g., 'branch-status', 'file-size')"
        ),
        required_debug="Check subcommand required",
        subcommands_help="Available check commands",
    ),
    CommandEntry(
        "check branch-status",
        "Check branch readiness status and optionally apply fixes",
        handler=f"{_CMD}.check_branch_status:execute_check_branch_status",
        configure=f"{_CMD}.check_branch_status:configure_check_branch_status",
    ),
    CommandEntry(
        "check file-size",
        "Check file sizes against maximum line count",
        handler=f"{_CMD}.check_file_sizes:execute_check_file_sizes",
        configure=f"{_CMD}.check_file_sizes:configure_check_file_size",
    ),
    CommandEntry(
        "gh-tool",
        "GitHub tool commands",
        kind="group",
        required_error=(
            "Please specify a gh-tool subcommand"
            " (e.g., 'get-base-branch', 'define-labels', 'issue-stats',"
            " 'set-status', 'merge-pr', 'checkout-issue-branch')"
        ),
        required_debug="gh-tool subcommand required",
        subcommands_help="Available GitHub tool commands",
    ),
    CommandEntry(
        "gh-tool get-base-branch",
        "Detect base branch for current feature branch",
        handler=f"{_CMD}.gh_tool:execute_get_base_branch",
        configure=f"{_CMD}.gh_tool:configure_get_base_branch",
    ),
    CommandEntry(
        "gh-tool define-labels",
        "Sync workflow status labels to GitHub",
        handler=f"{_CMD}.define_labels:execute_define_labels",
        configure=f"{_CMD}.define_labels:configure_define_labels",
    ),
    CommandEntry(
        "gh-tool issue-stats",
        "Display issue statistics by workflow status",
        handler=f"{_COORD}.issue_stats:execute_coordinator_issue_stats",
        configure=f"{_COORD}.issue_stats:configure_issue_stats",
    ),
    CommandEntry(
        "gh-tool checkout-issue-branch",
        "Checkout or create a branch linked to a GitHub issue",
        handler=f"{_CMD}.gh_tool:execute_checkout_issue_branch",
        configure=f"{_CMD}.gh_tool:configure_checkout_issue_branch",
    ),
    CommandEntry(
        "gh-tool set-status",
        "Update GitHub issue workflow status label",
        handler=f"{_CMD}.set_status:execute_set_status",
        configure=f"{_CMD}.set_status:configure_set_status",
    ),
    CommandEntry(
        "gh-tool merge-pr",
        "Squash-merge an issue's PR if nothing blocks it",
        handler=f"{_CMD}.merge_pr:execute_merge_pr",
        configure=f"{_CMD}.merge_pr:configure_merge_pr",
    ),
    CommandEntry(
        "gh-tool epic-run-hook",
        "Allow hook of the epic-run-operator agent: decide one tool call from stdin",
        handler=f"{_CMD}.epic_run_hook:execute_epic_run_hook",
        configure=f"{_CMD}.epic_run_hook:configure_epic_run_hook",
    ),
    CommandEntry(
        "git-tool",
        "Git tool commands",
        kind="group",
        required_error="Please specify a git-tool subcommand (e.g., 'compact-diff')",
        required_debug="git-tool subcommand required",
        subcommands_help="Available Git tool commands",
    ),
    CommandEntry(
        "git-tool compact-diff",
        "Generate compact git diff suppressing moved-code blocks",
        handler=f"{_CMD}.git_tool:execute_compact_diff",
        configure=f"{_CMD}.git_tool:configure_compact_diff",
    ),
    CommandEntry(
        "config",
        "Read user config values",
        kind="group",
        required_error="Please specify a config subcommand (e.g., 'get')",
        subcommands_help="Available config commands",
    ),
    CommandEntry(
        "config get",
        "Print readable config.toml values with their source",
        handler=f"{_CMD}.config:execute_config_get",
        configure=f"{_CMD}.config:configure_config_get",
    ),
    CommandEntry(
        "issue-timeline",
        "Print an issue's timeline as text or JSON",
        handler=f"{_CMD}.issue_timeline:execute_issue_timeline",
        configure=f"{_CMD}.issue_timeline:configure_issue_timeline",
    ),
    CommandEntry(
        "vscodeclaude",
        "Manage VSCode/Claude sessions for interactive workflow stages",
        kind="group",
        required_error="Please specify a subcommand (e.g., 'launch', 'status')",
        required_debug="vscodeclaude subcommand required",
        subcommands_help="VSCodeClaude commands",
    ),
    CommandEntry(
        "vscodeclaude launch",
        "Launch VSCode/Claude session for issues",
        handler=f"{_COORD}.commands_vscodeclaude:execute_coordinator_vscodeclaude",
        configure=f"{_COORD}.commands_vscodeclaude:configure_vscodeclaude_launch",
    ),
    CommandEntry(
        "vscodeclaude status",
        "Show current VSCode/Claude sessions",
        handler=(
            f"{_COORD}.commands_vscodeclaude:execute_coordinator_vscodeclaude_status"
        ),
        configure=f"{_COORD}.commands_vscodeclaude:configure_vscodeclaude_status",
        wide_help=False,
    ),
)

ENTRIES: dict[str, CommandEntry] = {entry.name: entry for entry in COMMANDS}


def load(target: str) -> Callable[..., Any]:
    """Import the module of a ``"module:function"`` target and return the function.

    The lookup runs on every call, so a test patching the function in its
    module takes effect.

    Args:
        target: ``"package.module:function"``.

    Returns:
        The function named by the target.
    """
    module_name, function_name = target.split(":")
    function: Callable[..., Any] = getattr(
        importlib.import_module(module_name), function_name
    )
    return function


def command_name(args: argparse.Namespace) -> str | None:
    """Return the registry name of the parsed command, e.g. "vscodeclaude launch".

    Returns:
        The command name, followed by its subcommand if any; None when no
        command was given.
    """
    if not args.command:
        return None
    cmd = str(args.command)
    sub = getattr(args, f"{cmd.replace('-', '_')}_subcommand", None)
    return f"{cmd} {sub}" if sub else cmd


def entry_for(args: argparse.Namespace) -> CommandEntry:
    """Return the registry entry of the parsed command.

    Returns:
        The entry of the command (a group's entry when no subcommand was
        given), or the ``help`` entry when no command was given.
    """
    name = command_name(args)
    return ENTRIES[name] if name else ENTRIES["help"]


# (category title, ordered command names): the layout of ``mcp-coder --help``.
HELP_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("SETUP", ("init", "install", "setup", "verify")),
    (
        "BACKGROUND DEVELOPMENT",
        (
            "analyse-issue",
            "create-plan",
            "review-plan",
            "implement",
            "rebase",
            "review-implementation",
            "create-pr",
            "fix-conflict",
            "fix-ci",
            "coordinator",
            "watch",
        ),
    ),
    (
        "INTERACTIVE DEVELOPMENT",
        ("icoder", "vscodeclaude launch", "vscodeclaude status", "hub"),
    ),
    (
        "TOOLS",
        (
            "prompt",
            "commit",
            "check branch-status",
            "check file-size",
            "gh-tool checkout-issue-branch",
            "gh-tool set-status",
            "gh-tool merge-pr",
            "gh-tool epic-run-hook",
            "gh-tool get-base-branch",
            "gh-tool define-labels",
            "gh-tool issue-stats",
            "git-tool compact-diff",
            "config get",
            "issue-timeline",
        ),
    ),
)
