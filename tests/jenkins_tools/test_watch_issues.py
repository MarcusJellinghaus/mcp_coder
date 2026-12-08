"""Unit tests for mcp_coder.jenkins_tools.watch_issues (config, git, GitHub and Jenkins faked)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations.console_log import IssueRead
from mcp_coder.jenkins_tools import watch_issues, watch_labels
from mcp_coder.mcp_workspace_github import RepoIdentifier
from tests.jenkins_tools.test_watch import build

Entry = watch_issues.Entry

SECTIONS: dict[str, Any] = {
    "mcp_coder": {
        "repo_url": "https://github.com/me/mcp_coder",
        "executor_job_path": "A/Executor",
    },
    "other": {"repo_url": "git@github.com:owner/other.git"},
}


class Fakes:
    """Recorded calls of the faked GitHub functions."""

    def __init__(self) -> None:
        self.reads: list[tuple[Any, str, list[int]]] = []
        self.waits: list[str] = []
        self.contexts: list[str] = []


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    """Fake config, origin remote, token, traffic log, reads and executor queue."""
    fakes = Fakes()
    config: dict[str, Any] = {"coordinator": {"repos": dict(SECTIONS)}}
    monkeypatch.setattr(watch_issues, "load_config", lambda: config)
    monkeypatch.setattr(
        watch_issues,
        "get_repository_identifier",
        lambda _cwd: RepoIdentifier.from_full_name("me/mcp_coder"),
    )
    monkeypatch.setattr(watch_issues, "get_github_token", lambda: "token")
    monkeypatch.setattr(watch_issues, "set_traffic_log_context", fakes.contexts.append)

    def read_issues(repo_id: Any, url: str, issues: list[int]) -> Any:
        fakes.reads.append((repo_id, url, issues))
        return watch_labels.IssueReads({}, [], None)

    def find_waiting_build(_client: object, job: str) -> object:
        fakes.waits.append(job)
        return None

    monkeypatch.setattr(watch_issues, "read_issues", read_issues)
    monkeypatch.setattr(watch_issues, "find_waiting_build", find_waiting_build)
    return fakes


def test_entry_read_at_is_none_before_a_read() -> None:
    assert Entry("", 43).read_at is None


def test_entry_read_at_is_the_last_reads_time() -> None:
    read_at = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
    entry = Entry("", 43)
    entry.last_read = IssueRead([], False, None, read_at=read_at)
    assert entry.read_at == read_at
    entry.last_read = IssueRead([], False, None)
    assert entry.read_at is None


def set_sections(monkeypatch: pytest.MonkeyPatch, sections: dict[str, Any]) -> None:
    config = {"coordinator": {"repos": sections}}
    monkeypatch.setattr(watch_issues, "load_config", lambda: config)


def setup(
    text: str, repo: str | None = None, job: str | None = "A/Executor"
) -> tuple[Any, list[str]]:
    result: tuple[Any, list[str]] = watch_issues.setup_issues(
        text, repo, job, Path(".")
    )
    return result


def summary(watch: Any) -> list[tuple[str, int, str | None]]:
    return [(e.name, e.issue, e.prefix) for e in watch.entries]


@pytest.mark.usefixtures("fakes")
def test_entries_map_to_sections_case_insensitively() -> None:
    watch, notes = setup("1490,owner/Other#12,1490")
    assert summary(watch) == [
        ("1490", 1490, "mcp_coder"),
        ("owner/Other#12", 12, "other"),
    ]
    assert [r.name for r in watch.repos] == ["me/mcp_coder", "owner/Other"]
    assert notes == []


@pytest.mark.usefixtures("fakes")
def test_spaces_and_empty_items_are_ignored() -> None:
    watch, _ = setup(" 1490 , ,me/mcp_coder#7 ")
    assert summary(watch) == [
        ("1490", 1490, "mcp_coder"),
        ("me/mcp_coder#7", 7, "mcp_coder"),
    ]


@pytest.mark.usefixtures("fakes")
def test_duplicates_count_once_with_the_first_spelling() -> None:
    watch, _ = setup("1490,me/MCP_CODER#1490,1490")
    assert summary(watch) == [("1490", 1490, "mcp_coder")]
    assert len(watch.repos) == 1


def test_entry_without_section_is_watched_by_labels_only(fakes: Fakes) -> None:
    watch, notes = setup("x/y#5")
    assert summary(watch) == [("x/y#5", 5, None)]
    assert notes == [
        "note: x/y#5: no [coordinator.repos.*] section for x/y; "
        "watching its GitHub labels only"
    ]
    assert [r.name for r in watch.repos] == ["x/y"]
    watch.repos[0].read()
    assert fakes.reads[0][1:] == ("https://github.com/x/y", [5])


def test_one_repo_reads_all_its_issues(fakes: Fakes) -> None:
    watch, _ = setup("1490,me/mcp_coder#12")
    assert len(watch.repos) == 1
    assert watch.repos[0].read() == {}
    repo_id, url, issues = fakes.reads[0]
    assert repo_id.full_name == "me/mcp_coder"
    assert url == "https://github.com/me/mcp_coder"
    assert issues == [1490, 12]
    assert watch.repos[0].entries == watch.entries
    assert fakes.contexts == ["jenkins_watch"]


def test_read_asks_for_always_then_current_entries_and_keeps_the_read(
    fakes: Fakes,
) -> None:
    watch, _ = setup("1490,me/mcp_coder#7")
    repo = watch.repos[0]
    assert repo.always == []
    assert repo.last is None
    repo.always = [7]
    repo.entries.append(Entry("me/mcp_coder#12", 12, "mcp_coder"))
    assert repo.read() == {}
    assert fakes.reads[0][2] == [7, 1490, 12]
    assert repo.last == watch_labels.IssueReads({}, [], None)


@pytest.mark.usefixtures("fakes")
def test_list_repo_checks_prs_single_repo_does_not() -> None:
    watch, _ = setup("1490")
    assert callable(watch.repos[0].prs)
    single = watch_issues.single_repo(MagicMock(), Entry("", 1490))
    assert single.prs is None


def test_section_keeps_its_url_and_hostname(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_sections(monkeypatch, {"ghe": {"repo_url": "git@ghe.corp.com:Team/Tool.git"}})
    watch, notes = setup("team/tool#3")
    assert notes == []
    watch.repos[0].read()
    repo_id, url, _ = fakes.reads[0]
    assert repo_id.hostname == "ghe.corp.com"
    assert url == "git@ghe.corp.com:Team/Tool.git"


@pytest.mark.usefixtures("fakes")
def test_repo_names_the_section_of_bare_entries() -> None:
    watch, notes = setup("1490,me/mcp_coder#2", repo="other")
    assert summary(watch) == [
        ("1490", 1490, "other"),
        ("me/mcp_coder#2", 2, "mcp_coder"),
    ]
    assert [r.name for r in watch.repos] == ["owner/other", "me/mcp_coder"]
    assert notes == []


@pytest.mark.usefixtures("fakes")
def test_repo_wins_over_another_section_with_the_same_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://github.com/me/mcp_coder"
    set_sections(monkeypatch, {"a": {"repo_url": url}, "b": {"repo_url": url}})
    watch, _ = setup("1490", repo="b")
    assert summary(watch) == [("1490", 1490, "b")]


@pytest.mark.usefixtures("fakes")
@pytest.mark.parametrize("repo", ["unknown", "nourl"])
def test_repo_without_section_or_url_is_an_error(
    monkeypatch: pytest.MonkeyPatch, repo: str
) -> None:
    set_sections(monkeypatch, {**SECTIONS, "nourl": {"executor_job_path": "A/E"}})
    with pytest.raises(ValueError, match=f"--repo {repo}"):
        setup("1490", repo=repo)


@pytest.mark.usefixtures("fakes")
def test_unknown_repo_is_fine_without_bare_entries() -> None:
    watch, _ = setup("me/mcp_coder#1", repo="unknown")
    assert summary(watch) == [("me/mcp_coder#1", 1, "mcp_coder")]


@pytest.mark.usefixtures("fakes")
def test_bare_entry_without_origin_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(watch_issues, "get_repository_identifier", lambda _cwd: None)
    with pytest.raises(ValueError, match="origin"):
        setup("1490")
    watch, _ = setup("me/mcp_coder#1")
    assert len(watch.entries) == 1


@pytest.mark.usefixtures("fakes")
@pytest.mark.parametrize("text", ["", " , ", "abc", "#12", "a/b/c#1", "a/b#", "12x"])
def test_bad_entry_text_is_an_error(text: str) -> None:
    with pytest.raises(ValueError, match="--issues"):
        setup(text)


@pytest.mark.usefixtures("fakes")
def test_skips_bad_sections(monkeypatch: pytest.MonkeyPatch) -> None:
    set_sections(
        monkeypatch,
        {
            "flag": True,
            "nourl": {"executor_job_path": "X"},
            "bad": {"repo_url": "not a url"},
            **SECTIONS,
        },
    )
    watch, notes = setup("1490")
    assert summary(watch) == [("1490", 1490, "mcp_coder")]
    assert notes == []


def test_no_token_notes_and_has_no_repos(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watch_issues, "get_github_token", lambda: None)
    watch, notes = setup("1490")
    assert len(watch.entries) == 1
    assert watch.repos == []
    assert notes == ["note: no GitHub token: no GitHub check, watching the logs only"]
    assert fakes.contexts == []


@pytest.mark.usefixtures("fakes")
def test_no_token_drops_entries_without_section(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(watch_issues, "get_github_token", lambda: None)
    watch, notes = setup("1490,x/y#5")
    assert summary(watch) == [("1490", 1490, "mcp_coder")]
    assert watch.repos == []
    assert notes == [
        "note: x/y#5: no [coordinator.repos.*] section for x/y and no GitHub "
        "token; not watched",
        "note: no GitHub token: no GitHub check, watching the logs only",
    ]


@pytest.mark.usefixtures("fakes")
def test_no_token_and_no_section_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch_issues, "get_github_token", lambda: None)
    with pytest.raises(ValueError, match="--issues: nothing to watch"):
        setup("x/y#5,owner/z#6")


def test_executor_job_section_else_job_else_none(fakes: Fakes) -> None:
    watch, _ = setup("1490,owner/other#1,x/y#2", job="B/Executor")
    client = MagicMock()
    assert [r.waiting(client) for r in watch.repos[:3]] == [False, False, False]
    assert fakes.waits == ["A/Executor", "B/Executor", "B/Executor"]
    watch, _ = setup("owner/other#1", job=None)
    assert watch.repos[0].waiting is None


def test_waiting_is_true_while_a_build_waits(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watch_issues, "find_waiting_build", lambda _c, _j: object())
    watch, _ = setup("1490")
    assert watch.repos[0].waiting(MagicMock()) is True
    assert fakes.waits == []


def test_combined_pattern_is_an_anchored_alternation() -> None:
    entries = [Entry("1490", 1490, "other"), Entry("a#1", 1, "a.b"), Entry("x/y#2", 2)]
    pattern = watch_issues.combined_pattern(entries)
    assert pattern.pattern == r"^(?:other - #1490|a\.b - #1) - "
    assert pattern.search("other - #1490 - implement - #5")
    assert pattern.search("a.b - #1 - implement - #5")
    assert not pattern.search("other - #14901 - implement - #5")
    assert not pattern.search("axb - #1 - implement - #5")
    assert not pattern.search("x other - #1490 - implement - #5")


def test_combined_pattern_is_none_without_prefixes() -> None:
    assert watch_issues.combined_pattern([Entry("x/y#2", 2)]) is None
    assert watch_issues.combined_pattern([]) is None


def test_entry_of_maps_by_prefix_and_issue() -> None:
    first, second = Entry("1490", 1490, "repo"), Entry("o/r#43", 43, "repo")
    entries = [first, second, Entry("x/y#43", 43)]
    assert watch_issues.entry_of(build(5, "running"), entries) is second
    named = build(6, "running", "repo - #1490 - implement - #6")
    assert watch_issues.entry_of(named, entries) is first
    other = build(7, "running", "other - #43 - implement - #7")
    assert watch_issues.entry_of(other, entries) is None
    assert watch_issues.entry_of(build(8, "running", "#8"), entries) is None


def test_found_names_takes_the_last_found_lines() -> None:
    lines = [
        "look-back: listing hit 100 builds",
        "unresolved 1490: A/Executor #5 failure",
        "unresolved owner/other#12: A/Executor #6 label status-04:failed",
    ]
    assert watch_issues.found_names(lines, 2) == ["1490", "owner/other#12"]
    assert watch_issues.found_names(lines, 0) == []
    assert watch_issues.found_names(["no unresolved failures since 10:00:00"], 0) == []
