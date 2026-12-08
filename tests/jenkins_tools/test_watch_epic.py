"""Unit tests for mcp_coder.jenkins_tools.watch_epic (config, git and GitHub faked)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mcp_coder.jenkins_tools import watch_epic, watch_issues
from tests.jenkins_tools.test_watch_issues import Fakes
from tests.jenkins_tools.test_watch_issues import fixture_fakes as fixture_fakes

HOME = "me/mcp_coder"


@pytest.fixture(name="epic_fakes")
def fixture_epic_fakes(fakes: Fakes, monkeypatch: pytest.MonkeyPatch) -> Fakes:
    """The fakes of setup_issues, plus the GitHub token setup_epic checks."""
    monkeypatch.setattr(watch_epic, "get_github_token", lambda: "token")
    return fakes


def ref(number: int, state: str = "open", repo: str = HOME) -> dict[str, Any]:
    return {"repo_full_name": repo, "number": number, "state": state}


def issue(number: int, **fields: Any) -> dict[str, Any]:
    return {"number": number, **fields}


def child(number: int, parent: int = 1, repo: str = HOME) -> dict[str, Any]:
    return issue(number, parent={"repo": repo, "number": parent})


@pytest.mark.parametrize(
    ("cached", "extra", "expected"),
    [
        pytest.param([issue(1)], [], {}, id="sub_issues missing"),
        pytest.param([issue(1, sub_issues=None)], [], {}, id="sub_issues None"),
        pytest.param([issue(1, sub_issues=[])], [], {}, id="sub_issues empty"),
        pytest.param([], [], {}, id="epic not cached"),
        pytest.param(
            [issue(1, sub_issues=[ref(5), ref(3, "closed")])],
            [],
            {(HOME, 5): "open", (HOME, 3): "closed"},
            id="refs of the epic's repo in order",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5, repo="x/y"), ref(6)])],
            [],
            {(HOME, 6): "open"},
            id="other-repo ref ignored",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5, repo="Me/MCP_Coder")])],
            [],
            {(HOME, 5): "open"},
            id="repo name case differs",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5)]), child(7), child(5)],
            [],
            {(HOME, 5): "open", (HOME, 7): None},
            id="parent fallback, listed ref not repeated",
        ),
        pytest.param(
            [
                issue(1),
                child(7, repo="x/y"),
                child(8, parent=2),
                child(9, repo="ME/mcp_coder"),
            ],
            [],
            {(HOME, 9): None},
            id="parent in another repo or another epic ignored",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(5)])],
            [("X/Y", 3), (HOME, 4), (HOME, 5)],
            {(HOME, 5): "open", ("x/y", 3): None, (HOME, 4): None},
            id="extras added, incl. another repo",
        ),
        pytest.param(
            [issue(1, sub_issues=[ref(1)]), child(1)],
            [(HOME, 1)],
            {},
            id="the epic itself never a candidate",
        ),
    ],
)
def test_candidates(
    cached: list[dict[str, Any]],
    extra: list[tuple[str, int]],
    expected: dict[tuple[str, int], str | None],
) -> None:
    found = watch_epic.candidates(cached, "Me/MCP_coder", 1, extra)
    assert found == expected
    assert list(found) == list(expected)


def setup(
    issues: str | None = None, repo: str | None = None
) -> tuple[watch_epic.Epic, watch_issues.WatchList, list[str]]:
    return watch_epic.setup_epic(1500, issues, repo, "A/Executor", Path("."))


@pytest.mark.usefixtures("epic_fakes")
def test_bare_epic_resolves_to_the_origin_section() -> None:
    epic, watch_list, notes = setup()
    assert epic.number == 1500
    assert epic.repo.name == "me/mcp_coder"
    assert epic.prefix == "mcp_coder"
    assert epic.extras == {}
    assert watch_list.entries == []
    assert watch_list.repos == [epic.repo]
    assert epic.repo.always == [1500]
    assert epic.repo.entries == []
    assert notes == []


@pytest.mark.usefixtures("epic_fakes")
def test_bare_epic_resolves_to_the_repo_section() -> None:
    epic, _, _ = setup(repo="other")
    assert epic.repo.name == "owner/other"
    assert epic.prefix == "other"


def test_extras_get_their_repos_and_always(epic_fakes: Fakes) -> None:
    epic, watch_list, notes = setup("owner/Other#12,me/mcp_coder#7,x/y#3")
    assert [r.name for r in watch_list.repos] == ["me/mcp_coder", "owner/Other", "x/y"]
    assert all(r.entries == [] for r in watch_list.repos)
    assert [r.always for r in watch_list.repos] == [[1500, 7], [12], [3]]
    assert {key: (e.name, e.prefix) for key, e in epic.extras.items()} == {
        ("owner/other", 12): ("owner/Other#12", "other"),
        ("me/mcp_coder", 7): ("me/mcp_coder#7", "mcp_coder"),
        ("x/y", 3): ("x/y#3", None),
    }
    assert notes == [
        "note: x/y#3: no [coordinator.repos.*] section for x/y; "
        "watching its GitHub labels only"
    ]
    watch_list.repos[0].read()
    assert epic_fakes.reads[0][2] == [1500, 7]


@pytest.mark.usefixtures("epic_fakes")
def test_no_github_token_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_epic, "get_github_token", lambda: None)
    with pytest.raises(ValueError, match="--epic: needs a GitHub token"):
        setup()


@pytest.mark.usefixtures("epic_fakes")
def test_setup_issues_errors_propagate() -> None:
    with pytest.raises(ValueError, match="--issues: invalid entry"):
        setup("abc")
