"""Tests for ``hub.core.watch.run_state``: the run folder of an epic."""

from __future__ import annotations

from pathlib import Path

from mcp_coder.hub.core.watch.run_state import run_dir


class TestRunDir:
    """``run_dir``: short form for the checkout's repo, long form otherwise."""

    def test_same_repo(self) -> None:
        assert run_dir(("me/mcp_coder", 40), "me/mcp_coder") == Path(
            ".scratch/epic_run_40"
        )

    def test_same_repo_case_differs(self) -> None:
        assert run_dir(("me/mcp_coder", 40), "Me/MCP_Coder") == Path(
            ".scratch/epic_run_40"
        )

    def test_other_repo(self) -> None:
        assert run_dir(("owner/repo", 12), "me/mcp_coder") == Path(
            ".scratch/epic_run_owner_repo_12"
        )

    def test_no_checkout_remote(self) -> None:
        assert run_dir(("owner/repo", 12), None) == Path(
            ".scratch/epic_run_owner_repo_12"
        )
