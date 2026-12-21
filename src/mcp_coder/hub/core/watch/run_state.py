"""Run-folder I/O of epic mode.

Format and rules: ``docs/hub/watch-contract.md``, section Run folder.
"""

from __future__ import annotations

from pathlib import Path

from ..model import IssueKey

SCRATCH = Path(".scratch")
"""Parent of every run folder, relative to the current folder."""


def run_dir(epic: IssueKey, checkout: str | None) -> Path:
    """Return the run folder of an epic.

    ``.scratch/epic_run_<N>`` for the checkout's repo, else
    ``.scratch/epic_run_<owner>_<repo>_<N>``.

    Args:
        epic: The epic's ``(owner/repo, number)``.
        checkout: The ``owner/repo`` of the current folder's git remote
            (``None``: none); compared case-insensitively.

    Returns:
        The folder, relative to the current folder.
    """
    repo, number = epic
    if checkout is not None and checkout.lower() == repo.lower():
        return SCRATCH / f"epic_run_{number}"
    owner, name = repo.split("/", 1)
    return SCRATCH / f"epic_run_{owner}_{name}_{number}"
