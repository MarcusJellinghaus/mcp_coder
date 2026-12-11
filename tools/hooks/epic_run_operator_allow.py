"""PreToolUse allow hook of the epic-run-operator agent.

Allows the agent's MCP write tools and exactly one Bash command,
``mcp-coder gh-tool merge-pr <N> > .scratch/merge_pr_<N>.log 2>&1``. The
output goes to a log file because the agent runs the command in the
background, and a background completion notice carries only the exit code:
the agent reads the result line from the log. Anything else gets no decision, so
Claude Code falls back to its normal permission handling (a prompt, or a
denial in a background agent). The hook never blocks: it only allows or
abstains, and always exits 0.

Claude Code passes the tool call as JSON on stdin; an allow is a JSON
object on stdout. Stdlib only, so the hook runs in any Python.
"""

from __future__ import annotations

import json
import re
import sys

ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "mcp__mcp-workspace__git_branch",
        "mcp__mcp-workspace__git_branch_delete",
        "mcp__mcp-workspace__github_issue_set_status",
    }
)

# Used with ``fullmatch``, not ``match`` with ``$``: ``$`` also accepts a
# trailing newline, which would let a second command through. ``[0-9]``,
# not ``\d``: ``\d`` also accepts non-ASCII digits. The redirect is part of
# the command because a background completion notice carries only the exit
# code; the agent reads the result from the log. ``\1`` ties the log name to
# the PR number, so one run cannot overwrite another PR's log.
MERGE_PR: re.Pattern[str] = re.compile(
    r"mcp-coder gh-tool merge-pr ([0-9]+) > \.scratch/merge_pr_\1\.log 2>&1"
)

ALLOW: dict[str, object] = {
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
    }
}


def decide(payload: object) -> dict[str, object] | None:
    """Return the allow decision for a hook payload, or None to abstain.

    Args:
        payload: The decoded hook input.

    Returns:
        ``ALLOW`` for an allowed MCP tool or the exact redirected
        ``merge-pr`` Bash command, else None.
    """
    if not isinstance(payload, dict):
        return None
    tool_name = payload.get("tool_name")
    if tool_name in ALLOWED_TOOLS:
        return ALLOW
    if tool_name != "Bash":
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if isinstance(command, str) and MERGE_PR.fullmatch(command):
        return ALLOW
    return None


def main() -> int:
    """Read the hook payload from stdin and print the decision, if any.

    Returns:
        Always 0: exit 2 would block the call, and this hook never blocks.
    """
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return 0
    decision = decide(payload)
    if decision is not None:
        sys.stdout.write(json.dumps(decision))
    return 0


if __name__ == "__main__":
    sys.exit(main())
