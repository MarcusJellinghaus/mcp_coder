"""get_folder_git_state on real repositories cloned from a local bare remote.

No mocks: the real ``git_status`` / ``git_branch`` read operations run, so the
mcp-workspace flag allowlist and git's porcelain v2 output are exercised.
"""

from pathlib import Path

import pytest

from mcp_coder.workflows.vscodeclaude.status import get_folder_git_state
from tests.conftest import BareRemote

pytestmark = pytest.mark.git_integration


def test_clean_clone_in_sync_with_upstream(bare_remote: BareRemote) -> None:
    assert get_folder_git_state(bare_remote.local_dir) == ("Clean", None)


def test_ahead_of_upstream_is_unpushed(bare_remote: BareRemote) -> None:
    bare_remote.commit_local("ahead")
    assert get_folder_git_state(bare_remote.local_dir) == ("Dirty", "unpushed")


def test_never_pushed_branch_with_commits_is_unpushed(
    bare_remote: BareRemote,
) -> None:
    bare_remote.local.git.checkout("-b", "topic")
    bare_remote.commit_local("topic")
    assert get_folder_git_state(bare_remote.local_dir) == ("Dirty", "unpushed")


def test_never_pushed_branch_without_commits_is_clean(
    bare_remote: BareRemote,
) -> None:
    bare_remote.local.git.checkout("-b", "topic")
    assert get_folder_git_state(bare_remote.local_dir) == ("Clean", None)


def test_gone_upstream_counts_as_pushed(bare_remote: BareRemote) -> None:
    local = bare_remote.local
    local.git.checkout("-b", "merged")
    bare_remote.commit_local("merged")
    local.git.push("-u", "origin", "merged")
    # Deleting the remote branch also drops origin/merged locally: upstream gone.
    local.git.push("origin", "--delete", "merged")
    assert get_folder_git_state(bare_remote.local_dir) == ("Clean", None)


def test_stash_is_dirty(bare_remote: BareRemote) -> None:
    Path(bare_remote.local_dir, "feat1.txt").write_text("changed", encoding="utf-8")
    bare_remote.local.git.stash("push")
    assert get_folder_git_state(bare_remote.local_dir) == ("Dirty", "stash")
