"""Shared git fixtures/helpers for the rebase workflow tests.

Kept local to ``tests.workflow_steps.rebase`` so the tests satisfy the Test Module
Independence contract (no imports from ``tests.utils``). ``git_repo_with_files``
and ``patched`` are injected via pytest conftest discovery; ``setup_git_config``
is imported directly, the orchestrator shim-result constants/helpers from
``tests.rebase_fixtures``.
"""

from pathlib import Path
from typing import Any

import pytest
from git import Repo

from mcp_coder.mcp_workspace_git import checkout_branch, create_branch, rebase_start
from tests.rebase_fixtures import patched  # noqa: F401


def setup_git_config(repo: Repo) -> None:
    """Configure git user for a repository (required for commits)."""
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test User")
        config.set_value("user", "email", "test@example.com")


@pytest.fixture
def git_repo_with_files(tmp_path: Path) -> tuple[Repo, Path]:
    """Create a git repository with sample committed files.

    Returns:
        The ``Repo`` object and the project directory path.
    """
    project_dir = tmp_path / "test_project"
    project_dir.mkdir()

    repo = Repo.init(project_dir)
    setup_git_config(repo)

    sample_files = {
        "README.md": "# Test Project\n\nSample project for testing.",
        "main.py": "def main():\n    print('Hello, World!')",
        "config.yml": "debug: false\nport: 8080",
    }
    for name, content in sample_files.items():
        (project_dir / name).write_text(content)

    repo.index.add(list(sample_files.keys()))
    repo.index.commit("Initial commit with sample files")

    return repo, project_dir


# --- Conflict-repo helpers (test_git_helpers.py, test_conflicts.py) ---

_ANCESTOR = b"shared line\n"
_BASE_VERSION = b"base edit\n"
_FEATURE_VERSION = b"feature edit\n"


def _write_and_commit(
    repo: Any, project_dir: Path, name: str, data: bytes, message: str
) -> None:
    """Write ``data`` to ``name`` (creating parent dirs), stage and commit."""
    path = project_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    repo.index.add([name])
    repo.index.commit(message)


def _start_conflicted_rebase(
    repo: Any,
    project_dir: Path,
    filename: str,
    ancestor: bytes = _ANCESTOR,
    base_version: bytes = _BASE_VERSION,
    feature_version: bytes | None = _FEATURE_VERSION,
) -> str:
    """Create a base/feature divergence on ``filename`` and start the rebase.

    Both branches edit the same file (``feature_version=None`` deletes it on
    the feature branch instead, producing a delete/modify conflict). Leaves
    the repo stopped at the conflict and returns the base branch name.
    """
    base_branch = str(repo.active_branch.name)
    _write_and_commit(repo, project_dir, filename, ancestor, f"Add {filename}")
    assert create_branch("feature", project_dir)
    assert checkout_branch(base_branch, project_dir)
    _write_and_commit(repo, project_dir, filename, base_version, "Base edit")
    assert checkout_branch("feature", project_dir)
    if feature_version is None:
        repo.index.remove([filename], working_tree=True)
        repo.index.commit(f"Delete {filename}")
    else:
        _write_and_commit(repo, project_dir, filename, feature_version, "Feature edit")
    result = rebase_start(project_dir, base_branch)
    assert result["status"] == "stopped_on_conflict", result
    return base_branch
