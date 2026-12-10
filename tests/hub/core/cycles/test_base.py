"""Tests for hub.core.cycles.base: ``cycle_repos`` (D-28)."""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.hub.core.cycles.base import cycle_repos
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import make_repo_ref

# config.toml order: "late" is listed first in refs but ordered last
REGISTRY = RepoRegistry(
    refs=(make_repo_ref("late", 2), make_repo_ref("a", 0), make_repo_ref("b", 1))
)
ALL_ON: dict[str, Any] = {
    "launch": {"interactive": True},
    "repos": {
        "a": {"interactive": True},
        "b": {"interactive": True},
        "late": {"interactive": True},
    },
}


def _with(path: str, value: Any) -> dict[str, Any]:
    """Return ``ALL_ON`` with one dotted path set."""
    data: dict[str, Any] = {
        "launch": dict(ALL_ON["launch"]),
        "repos": {k: dict(v) for k, v in ALL_ON["repos"].items()},
    }
    *parents, leaf = path.split(".")
    node = data
    for part in parents:
        node = node.setdefault(part, {})
    node[leaf] = value
    return data


@pytest.mark.parametrize(
    ("data", "options", "expected"),
    [
        (ALL_ON, HubOptions(), ("a", "b", "late")),
        (_with("launch.interactive", False), HubOptions(), ()),
        ({}, HubOptions(), ()),
        ({"launch": {"interactive": True}}, HubOptions(), ("a", "b", "late")),
        (ALL_ON, HubOptions(no_launch=True), ()),
        (_with("repos.b.show", False), HubOptions(), ("a", "late")),
        (_with("repos.a.interactive", False), HubOptions(), ("b", "late")),
    ],
    ids=[
        "all-on-config-order",
        "global-toggle-off",
        "global-default-off",
        "repo-defaults-on",
        "no-launch",
        "show-off",
        "repo-toggle-off",
    ],
)
def test_cycle_repos_table(
    data: dict[str, Any], options: HubOptions, expected: tuple[str, ...]
) -> None:
    assert cycle_repos("interactive", REGISTRY, Settings(data), options) == expected


def test_cycle_repos_reads_the_cycles_own_toggle() -> None:
    data = {"launch": {"bot": True}, "repos": {"a": {"bot": True}}}
    settings = Settings(data)
    assert cycle_repos("bot", REGISTRY, settings, HubOptions()) == ("a",)
    assert not cycle_repos("interactive", REGISTRY, settings, HubOptions())


BOT_ON: dict[str, Any] = {"launch": {"bot": True}}
JOB_REGISTRY = RepoRegistry(
    refs=(
        dataclasses.replace(make_repo_ref("a", 0), executor_job_path="Folder/a"),
        make_repo_ref("b", 1),
    )
)


@pytest.mark.parametrize(
    ("data", "options", "expected"),
    [
        (BOT_ON, HubOptions(), ("a",)),
        (
            {"launch": {"bot": True}, "repos": {"b": {"bot": True}}},
            HubOptions(),
            ("a", "b"),
        ),
        ({"launch": {"bot": True}, "repos": {"a": {"bot": False}}}, HubOptions(), ()),
        ({}, HubOptions(), ()),
        (BOT_ON, HubOptions(no_launch=True), ()),
    ],
    ids=[
        "job-path-in-no-job-path-out",
        "no-job-path-saved-true",
        "explicit-false",
        "global-off",
        "no-launch",
    ],
)
def test_cycle_repos_bot_rule(
    data: dict[str, Any], options: HubOptions, expected: tuple[str, ...]
) -> None:
    assert cycle_repos("bot", JOB_REGISTRY, Settings(data), options) == expected


def test_cycle_repos_bot_without_job_paths_is_empty() -> None:
    assert not cycle_repos("bot", REGISTRY, Settings(BOT_ON), HubOptions())


def test_cycle_repos_bot_never_validates_the_executor_section() -> None:
    with patch(
        "mcp_coder.utils.repo_config.validate_repo_config",
        side_effect=AssertionError("must not validate"),
    ):
        result = cycle_repos("bot", JOB_REGISTRY, Settings(BOT_ON), HubOptions())
    assert result == ("a",)
