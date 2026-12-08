"""Shared classification for the LLM timing tools.

``tool_bucket`` maps a tool name to a coarse category (read, write, pytest, ...).
``classify_prompt`` maps a workflow prompt to ``(workflow, step)`` by its
opening text; the templates live in ``src/mcp_coder/prompts/prompts.md`` and
``src/mcp_coder/workflows/``. Unknown prompts come back as ``other`` with
their first words, so new templates show up instead of disappearing.
"""

import re

_TOOL_BUCKETS: dict[str, str] = {
    # reading files / code / references
    "read_file": "read",
    "list_directory": "read",
    "search_files": "read",
    "read_reference_file": "read",
    "list_reference_directory": "read",
    "search_reference_files": "read",
    "get_reference_projects": "read",
    "get_library_source": "read",
    "search_library_files": "read",
    "list_symbols": "read",
    "find_references": "read",
    "check_file_size": "read",
    "get_base_branch": "read",
    "Read": "read",
    "Glob": "read",
    "Grep": "read",
    # writing files
    "save_file": "write",
    "edit_file": "write",
    "append_file": "write",
    "move_file": "write",
    "delete_this_file": "write",
    "delete_directory": "write",
    "Write": "write",
    "Edit": "write",
    "move_symbol": "refactor",
    "move_module": "refactor",
    "rename_symbol": "refactor",
    # checks
    "run_pytest_check": "pytest",
    "run_pylint_check": "pylint",
    "run_mypy_check": "mypy",
    "run_ruff_check": "ruff",
    "run_ruff_fix": "ruff",
    "run_format_code": "format",
    "run_vulture_check": "other_checks",
    "run_lint_imports_check": "other_checks",
    "run_tach_check": "other_checks",
    "run_deptry_check": "other_checks",
    "run_bandit_check": "other_checks",
    # git / github
    "git": "git",
    "git_commit": "git_write",
    "git_push": "git_write",
    "git_push_force": "git_write",
    "git_branch": "git_write",
    "git_branch_delete": "git_write",
    "check_branch_status": "ci_status",
    # harness
    "ToolSearch": "toolsearch",
    "Agent": "subagent",
    "Task": "subagent",
    "sleep": "sleep",
    "Bash": "bash",
    "PowerShell": "bash",
}


def tool_bucket(name: str) -> str:
    """Return the coarse category of a tool name (MCP prefix stripped)."""
    short = name.rsplit("__", 1)[-1] if name.startswith("mcp__") else name
    if short in _TOOL_BUCKETS:
        return _TOOL_BUCKETS[short]
    if short.startswith("github_"):
        return "github"
    return f"other:{short}"


# (regex on the prompt start, workflow, step). ``review_?`` is resolved later
# from the reviewer prompt that ran before it on the same branch.
_PROMPT_RULES: list[tuple[str, str, str]] = [
    (r"## Discuss implementation steps", "create_plan", "1_analysis"),
    (r"Let's review the plan with simplicity", "create_plan", "2_simplify"),
    (r"## Implementation Plan Request", "create_plan", "3_write_plan"),
    (r"You are a senior reviewer running headless", "review_plan", "reviewer"),
    (r"You are a senior code reviewer running headless", "review_impl", "reviewer"),
    (r"You are a technical lead triaging a review", "review_?", "triage"),
    (r"Apply the following fixes now", "review_?", "apply_fixes"),
    (
        r"Your previous response did not contain a valid verdict",
        "review_?",
        "verdict_retry",
    ),
    (r"Read implementation steps in `pr_info/steps/`", "implement", "task_tracker"),
    (
        r"The file `pr_info/TASK_TRACKER.md` (has an invalid|is still invalid)",
        "implement",
        "task_tracker_fix",
    ),
    (r"Implement ONE step from the task tracker", "implement", "implement_step"),
    (r"Fix the failing tests named", "implement", "check_fix_tests"),
    (r"Fix the findings reported by the checkers", "implement", "check_fix_findings"),
    (
        r"Please check .*TASK_TRACKER\.md for unchecked tasks",
        "implement",
        "finalisation",
    ),
    (r"Analyze the git diff and generate a commit message", "commit", "commit_message"),
    (r"Generate a PR title and body", "create_pr", "pr_summary"),
    (r"An open pull request has new commits", "create_pr", "pr_refresh"),
    (r"Analyze the CI pipeline failure", "ci_fix", "analysis"),
    (r"Fix the CI pipeline failure", "ci_fix", "fix"),
    (r"You are resolving merge conflicts during a rebase", "rebase", "conflicts"),
    (
        r"The rebase of the current feature branch onto its base branch introduced",
        "rebase",
        "regression_fix",
    ),
    (r"Reply with OK|Edit the file \.scratch/mcp_coder_verify\.md", "verify", "probe"),
]
_COMPILED = [(re.compile(p), w, s) for p, w, s in _PROMPT_RULES]


def classify_prompt(prompt: str) -> tuple[str, str]:
    """Map a prompt to ``(workflow, step)`` by its opening text.

    Args:
        prompt: The full prompt text.

    Returns:
        The matching ``(workflow, step)``; ``("interactive", "/cmd")`` for a
        slash command; ``("other", <first words>)`` otherwise.
    """
    text = prompt.lstrip()
    head = text[:400]
    for regex, workflow, step in _COMPILED:
        if regex.match(head):
            return workflow, step
    if text.startswith("/"):
        return "interactive", text.split()[0]
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return "other", first[:50]
