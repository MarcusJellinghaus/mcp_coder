"""Single source of truth for CLI command descriptions and categories.

This module is intentionally dependency-free: it imports nothing from within
``mcp_coder.cli`` (only stdlib/typing). Both the categorized help overview
(``cli/commands/help.py``) and the individual subparsers
(``cli/parsers.py`` / ``cli/workflow_parsers.py`` / ``cli/interactive_parsers.py`` /
``cli/gh_parsers.py``) read from these constants, so a
command's description cannot drift between the two.
"""

from __future__ import annotations

# Display-name -> canonical description. Each leaf subparser passes
# ``help=COMMAND_DESCRIPTIONS["<display-name>"]`` so the overview text and the
# per-command ``--help`` text are the same string.
COMMAND_DESCRIPTIONS: dict[str, str] = {
    "init": "Initialize project: create config, deploy Claude skills and agents, write .mcp-file-access",
    "install": "Install mcp-coder into a target environment",
    "setup": "Set up the project as declared in [tool.mcp-coder.setup]",
    "verify": "Check config, git, GitHub, Jenkins, Claude CLI, LLM provider and MCP servers",
    "create-plan": "Generate implementation plan for a GitHub issue",
    "review-plan": "Run automated review of an implementation plan",
    "implement": "Execute implementation workflow",
    "rebase": "Automatically rebase the current branch onto its base branch",
    "review-implementation": "Run automated review of an implementation",
    "create-pr": "Create pull request with AI-generated summary",
    "fix-conflict": "Rebase onto base branch to resolve a merge conflict",
    "fix-ci": "Run the CI auto-fix loop to resolve a failing PR",
    "coordinator": "Monitor GitHub issues and dispatch automated workflows",
    "icoder": "Interactive terminal chat for LLM-assisted coding",
    "vscodeclaude launch": "Launch VSCode/Claude session for issues",
    "vscodeclaude status": "Show current VSCode/Claude sessions",
    "hub": "Open the hub window over all configured repos",
    "prompt": "Send prompt to configured LLM",
    "commit": "Auto-generate commit message using LLM",
    "check branch-status": "Check branch readiness status and optionally apply fixes",
    "check file-size": "Check file sizes against maximum line count",
    "gh-tool checkout-issue-branch": "Checkout or create a branch linked to a GitHub issue",
    "gh-tool set-status": "Update GitHub issue workflow status label",
    "gh-tool merge-pr": "Squash-merge an issue's PR if nothing blocks it",
    "gh-tool get-base-branch": "Detect base branch for current feature branch",
    "gh-tool define-labels": "Sync workflow status labels to GitHub",
    "gh-tool issue-stats": "Display issue statistics by workflow status",
    "git-tool compact-diff": "Generate compact git diff suppressing moved-code blocks",
    "config get": "Print readable config.toml values with their source",
    "issue-timeline": "Print an issue's timeline as text or JSON",
}

# (category_title, ordered command names) - the single readable layout source.
COMMAND_CATEGORIES: list[tuple[str, list[str]]] = [
    ("SETUP", ["init", "install", "setup", "verify"]),
    (
        "BACKGROUND DEVELOPMENT",
        [
            "create-plan",
            "review-plan",
            "implement",
            "rebase",
            "review-implementation",
            "create-pr",
            "fix-conflict",
            "fix-ci",
            "coordinator",
        ],
    ),
    (
        "INTERACTIVE DEVELOPMENT",
        ["icoder", "vscodeclaude launch", "vscodeclaude status", "hub"],
    ),
    (
        "TOOLS",
        [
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
        ],
    ),
]
