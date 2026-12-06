"""Tests for hub.core.repos: registry lookups."""

from __future__ import annotations

from mcp_coder.hub.core.repos import RepoName, RepoRef, RepoRegistry


def _ref(name: str, full_name: str, order: int) -> RepoRef:
    return RepoRef(
        name=RepoName(name),
        full_name=full_name,
        repo_url=f"https://github.com/{full_name}",
        executor_job_path=None,
        order=order,
        auto_merge=False,
        update_issue_labels=True,
        post_issue_comments=True,
    )


REGISTRY = RepoRegistry(
    refs=(_ref("coder", "owner/repo", 0), _ref("utils", "Owner/Utils", 1)),
    errors={RepoName("broken"): "missing repo_url"},
)


def test_by_name() -> None:
    ref = REGISTRY.by_name("utils")
    assert ref is not None
    assert ref.full_name == "Owner/Utils"
    assert REGISTRY.by_name("broken") is None
    assert REGISTRY.by_name("Utils") is None


def test_by_full_name_is_casefolded() -> None:
    ref = REGISTRY.by_full_name("OWNER/REPO")
    assert ref is not None
    assert ref.name == "coder"
    assert REGISTRY.by_full_name("owner/utils") is REGISTRY.refs[1]
    assert REGISTRY.by_full_name("owner/other") is None


def test_canonical_key_uses_registry_spelling() -> None:
    assert REGISTRY.canonical_key("OWNER/Repo", 5) == ("owner/repo", 5)
    assert REGISTRY.canonical_key("owner/utils", 7) == ("Owner/Utils", 7)
    assert REGISTRY.canonical_key("owner/unknown", 5) is None


def test_empty_registry() -> None:
    registry = RepoRegistry()
    assert registry.refs == ()
    assert not registry.errors
    assert registry.by_name("coder") is None
