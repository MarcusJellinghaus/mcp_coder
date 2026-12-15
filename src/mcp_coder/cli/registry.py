"""Registry of every CLI command: display name, summary, kind and help category.

Data only and cheap to import: this module imports nothing but the stdlib, so
``mcp-coder --help`` and the parser builder can read it without loading any
command module. Both the categorized help overview (``cli/help.py``) and the
individual subparsers read their texts from here, so a command's description
cannot drift between the two.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CommandEntry:
    """One CLI command or command group.

    Attributes:
        name: Display name, e.g. ``"create-plan"``, ``"gh-tool merge-pr"`` or
            ``"check"``.
        summary: For a leaf, its ``help=`` text and overview description; for a
            group, the group's ``help=`` text.
        kind: ``"leaf"`` for a runnable command, ``"group"`` for a node that
            only holds subcommands.
        hidden: True only for the ``help`` command, which is not listed.
    """

    name: str
    summary: str
    kind: Literal["leaf", "group"] = "leaf"
    hidden: bool = False


# Order matches the order in which the parser adds the subparsers; a group comes
# before its leaves.
COMMANDS: tuple[CommandEntry, ...] = (
    CommandEntry("help", "", hidden=True),
    CommandEntry(
        "init",
        "Initialize project: create config, deploy Claude skills and agents,"
        " write .mcp-file-access",
    ),
    CommandEntry("install", "Install mcp-coder into a target environment"),
    CommandEntry("setup", "Set up the project as declared in [tool.mcp-coder.setup]"),
    CommandEntry(
        "verify",
        "Check config, git, GitHub, Jenkins, Claude CLI, LLM provider and MCP servers",
    ),
    CommandEntry("prompt", "Send prompt to configured LLM"),
    CommandEntry("commit", "Auto-generate commit message using LLM"),
    CommandEntry("implement", "Execute implementation workflow"),
    CommandEntry("icoder", "Interactive terminal chat for LLM-assisted coding"),
    CommandEntry("hub", "Open the hub window over all configured repos"),
    CommandEntry(
        "rebase", "Automatically rebase the current branch onto its base branch"
    ),
    CommandEntry("create-plan", "Generate implementation plan for a GitHub issue"),
    CommandEntry("review-plan", "Run automated review of an implementation plan"),
    CommandEntry("review-implementation", "Run automated review of an implementation"),
    CommandEntry("create-pr", "Create pull request with AI-generated summary"),
    CommandEntry("fix-conflict", "Rebase onto base branch to resolve a merge conflict"),
    CommandEntry("fix-ci", "Run the CI auto-fix loop to resolve a failing PR"),
    CommandEntry(
        "coordinator", "Monitor GitHub issues and dispatch automated workflows"
    ),
    CommandEntry(
        "check",
        "Check commands for branch and code status verification",
        kind="group",
    ),
    CommandEntry(
        "check branch-status",
        "Check branch readiness status and optionally apply fixes",
    ),
    CommandEntry("check file-size", "Check file sizes against maximum line count"),
    CommandEntry("gh-tool", "GitHub tool commands", kind="group"),
    CommandEntry(
        "gh-tool get-base-branch", "Detect base branch for current feature branch"
    ),
    CommandEntry("gh-tool define-labels", "Sync workflow status labels to GitHub"),
    CommandEntry("gh-tool issue-stats", "Display issue statistics by workflow status"),
    CommandEntry(
        "gh-tool checkout-issue-branch",
        "Checkout or create a branch linked to a GitHub issue",
    ),
    CommandEntry("gh-tool set-status", "Update GitHub issue workflow status label"),
    CommandEntry("gh-tool merge-pr", "Squash-merge an issue's PR if nothing blocks it"),
    CommandEntry("git-tool", "Git tool commands", kind="group"),
    CommandEntry(
        "git-tool compact-diff",
        "Generate compact git diff suppressing moved-code blocks",
    ),
    CommandEntry("config", "Read user config values", kind="group"),
    CommandEntry("config get", "Print readable config.toml values with their source"),
    CommandEntry("issue-timeline", "Print an issue's timeline as text or JSON"),
    CommandEntry(
        "vscodeclaude",
        "Manage VSCode/Claude sessions for interactive workflow stages",
        kind="group",
    ),
    CommandEntry("vscodeclaude launch", "Launch VSCode/Claude session for issues"),
    CommandEntry("vscodeclaude status", "Show current VSCode/Claude sessions"),
)

ENTRIES: dict[str, CommandEntry] = {entry.name: entry for entry in COMMANDS}

# (category title, ordered command names): the layout of ``mcp-coder --help``.
HELP_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("SETUP", ("init", "install", "setup", "verify")),
    (
        "BACKGROUND DEVELOPMENT",
        (
            "create-plan",
            "review-plan",
            "implement",
            "rebase",
            "review-implementation",
            "create-pr",
            "fix-conflict",
            "fix-ci",
            "coordinator",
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
            "gh-tool get-base-branch",
            "gh-tool define-labels",
            "gh-tool issue-stats",
            "git-tool compact-diff",
            "config get",
            "issue-timeline",
        ),
    ),
)
