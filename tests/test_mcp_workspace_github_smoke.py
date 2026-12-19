"""Smoke test for mcp_workspace_github shim."""


def test_shim_importable() -> None:
    """Shim module can be imported."""
    import mcp_coder.mcp_workspace_github

    assert mcp_coder.mcp_workspace_github


def test_all_exports_defined() -> None:
    """__all__ has expected count."""
    from mcp_coder.mcp_workspace_github import __all__

    assert len(__all__) == 62


def test_parse_base_branch_importable() -> None:
    """parse_base_branch is re-exported from the shim and callable."""
    from mcp_coder.mcp_workspace_github import __all__, parse_base_branch

    assert callable(parse_base_branch)
    assert "parse_base_branch" in __all__
    assert parse_base_branch("### Base Branch\n\nfeature/x\n") == "feature/x"


def test_repo_alerts_api_importable() -> None:
    """The repo security-alerts API is re-exported from the shim."""
    from mcp_coder.mcp_workspace_github import __all__, get_repo_alerts

    assert callable(get_repo_alerts)
    for name in ("RepoAlertItem", "RepoAlertKind", "RepoAlerts", "get_repo_alerts"):
        assert name in __all__


def test_invalidate_branch_entry_importable() -> None:
    """invalidate_branch_entry is re-exported from the shim and callable."""
    from mcp_coder.mcp_workspace_github import __all__, invalidate_branch_entry

    assert callable(invalidate_branch_entry)
    assert "invalidate_branch_entry" in __all__


def test_issue_identity_mismatch_error_importable() -> None:
    """IssueIdentityMismatchError is re-exported and is a ValueError."""
    from mcp_coder.mcp_workspace_github import IssueIdentityMismatchError, __all__

    assert "IssueIdentityMismatchError" in __all__
    assert issubclass(IssueIdentityMismatchError, ValueError)


def test_set_traffic_log_context_importable() -> None:
    """set_traffic_log_context is re-exported from the shim and callable."""
    from mcp_coder.mcp_workspace_github import __all__, set_traffic_log_context

    assert callable(set_traffic_log_context)
    assert "set_traffic_log_context" in __all__


def test_get_github_token_importable() -> None:
    """get_github_token is re-exported from the shim and callable."""
    from mcp_coder.mcp_workspace_github import __all__, get_github_token

    assert callable(get_github_token)
    assert "get_github_token" in __all__


def test_create_empty_issue_data_importable() -> None:
    """create_empty_issue_data is re-exported from the shim and returns an empty issue."""
    from mcp_coder.mcp_workspace_github import __all__, create_empty_issue_data

    assert create_empty_issue_data()["number"] == 0
    assert "create_empty_issue_data" in __all__


def test_key_symbols_importable() -> None:
    """Key symbols can be imported and are real implementations."""
    from mcp_coder.mcp_workspace_github import (
        BaseGitHubManager,
        CheckResult,
        CIResultsManager,
        GithubException,
        IssueManager,
        LabelsManager,
        PullRequestData,
        PullRequestManager,
        RepoIdentifier,
        get_authenticated_username,
        verify_github,
    )

    assert callable(get_authenticated_username)
    assert callable(verify_github)
    assert BaseGitHubManager is not None
    assert CheckResult is not None
    assert CIResultsManager is not None
    assert GithubException is not None
    assert IssueManager is not None
    assert LabelsManager is not None
    assert PullRequestManager is not None
    assert RepoIdentifier is not None
    assert PullRequestData is not None
