"""Tests for the GitHub target helper (project directory or repo URL)."""

from pathlib import Path

import pytest

from mcp_coder.workflow_utils.github_target import manager_kwargs


def test_path_gives_project_dir(tmp_path: Path) -> None:
    assert manager_kwargs(tmp_path) == {"project_dir": tmp_path}


@pytest.mark.parametrize(
    "url",
    [
        pytest.param("https://github.com/o/r.git", id="https_git"),
        pytest.param("git@github.com:o/r.git", id="ssh"),
        pytest.param("https://github.com/o/r", id="https"),
    ],
)
def test_url_gives_normalised_repo_url(url: str) -> None:
    assert manager_kwargs(url) == {"repo_url": "https://github.com/o/r"}


def test_invalid_url_raises() -> None:
    with pytest.raises(ValueError):
        manager_kwargs("not a url")
