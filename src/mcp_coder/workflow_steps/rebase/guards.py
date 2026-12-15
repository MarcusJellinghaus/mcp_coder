"""Pre-rebase guards for the ``mcp-coder rebase`` workflow."""

from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    BaseBranchSource,
    get_current_branch_name,
    get_remote_url,
    get_working_tree_status,
    is_rebase_in_progress,
    list_tree,
)
from mcp_coder.mcp_workspace_github import detect_base_branch_with_source
from mcp_coder.workflow_steps.commit import check_formatter_config

_STANDARD_BASES = {"main", "master"}


def _preflight(project_dir: Path) -> str | None:
    """Return ``None`` if the repo is safe to rebase, else an error message.

    Checks, in order: a clean working tree, no rebase/merge in progress, HEAD not
    on ``main``/``master``, an ``origin`` remote present, and a resolvable
    formatter configuration. Each failing check
    short-circuits with a human-readable reason (the caller maps this to exit
    code ``2``).
    """
    status = get_working_tree_status(project_dir)
    if not status["success"]:
        detail = (status["stderr"] or "").strip() or status["error"]
        return f"Could not read working tree status: {detail}"
    if not status["clean"]:
        return "Working tree not clean"

    if is_rebase_in_progress(project_dir):
        return "Repository is mid-rebase/merge"

    if get_current_branch_name(project_dir) in _STANDARD_BASES:
        return "Refusing to rebase main/master"

    if get_remote_url(project_dir) is None:
        return "Remote 'origin' not found"

    return check_formatter_config(project_dir, warn_legacy_key=True)


def _resolve_base_branch(
    project_dir: Path, base_branch_arg: str | None
) -> tuple[str | None, str | None]:
    """Return ``(base_branch, error)`` — exactly one side is non-``None``.

    An explicit ``base_branch_arg`` wins verbatim (no detection). Otherwise
    ``detect_base_branch_with_source`` runs; a base named in the issue's
    ``### Base Branch`` is accepted as-is — that section is only used when the
    issue body is trusted, otherwise detection falls back to the PR,
    merge-base or default heuristics — and a base found by those heuristics
    is accepted only when it is ``main``/``master``. Any
    other or undetectable base returns an error asking for ``--base-branch``.
    """
    if base_branch_arg:
        return (base_branch_arg, None)

    detected = detect_base_branch_with_source(project_dir)
    if detected is None:
        return (None, "Could not detect base branch; pass --base-branch")
    branch, source = detected
    if source is BaseBranchSource.ISSUE or branch in _STANDARD_BASES:
        return (branch, None)
    return (
        None,
        f"Base '{branch}' was detected from {source.value}, not named in the "
        "issue; add '### Base Branch' to the issue (only honoured when the issue "
        "body is trusted — see docs/repository-setup/github.md) or pass "
        "--base-branch",
    )


def _check_pr_info_absent_on_base(project_dir: Path, base_branch: str) -> str | None:
    """Return ``None`` if ``pr_info/`` is absent on ``origin/<base>``, else an error.

    Any entry under ``pr_info/`` on the base branch is refused (the base must not
    already carry ``pr_info/``). A failed listing (e.g. missing
    ``origin/<base>``) is an error too — never read as "absent".
    """
    listing = list_tree(project_dir, f"origin/{base_branch}", "pr_info")
    if not listing["success"]:
        detail = (listing["stderr"] or "").strip() or listing["error"]
        return f"Could not list pr_info/ on origin/{base_branch}: {detail}"
    return f"pr_info/ present on origin/{base_branch}" if listing["entries"] else None
