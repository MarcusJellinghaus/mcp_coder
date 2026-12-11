"""Tests for hub.core.favourite_entries: stored ``favourites.local`` entries."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.favourite_entries import (
    LOCAL_FAVOURITES_KEY,
    clean_local_favourites,
    local_favourite_keys,
    parse_stored,
)
from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.settings import DEFAULTS, Settings
from tests.hub.conftest import make_registry


def _settings(*entries: object) -> Settings:
    return Settings({"favourites": {"local": list(entries)}})


def test_local_favourites_key() -> None:
    assert LOCAL_FAVOURITES_KEY == "favourites.local"


def test_local_favourites_default_is_empty() -> None:
    assert DEFAULTS["favourites"] == {"local": []}
    assert Settings({}).get(LOCAL_FAVOURITES_KEY) == []


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ("o/r#5", ("o/r", 5)),
        ("Owner/Repo#123", ("Owner/Repo", 123)),
        ("o/r5", None),
        ("or#5", None),
        ("o/r/x#5", None),
        ("o/r#x", None),
        ("o/r#-5", None),
        ("o/r#0", None),
        ("o/r#", None),
        ("/r#5", None),
        ("o/#5", None),
        ("#5", None),
        ("", None),
    ],
)
def test_parse_stored(entry: str, expected: IssueKey | None) -> None:
    assert parse_stored(entry) == expected


@pytest.mark.parametrize(
    "raw", [None, "o/r#1", 5, {"o/r#1": True}], ids=["none", "str", "int", "dict"]
)
def test_clean_local_favourites_non_list_is_empty(raw: object) -> None:
    assert clean_local_favourites(raw) == []


def test_clean_local_favourites_drops_bad_and_duplicate_entries() -> None:
    raw = ["o/r#2", 7, None, "bad", "O/R#2", "o/r#1", ["o/r#3"], "o/r#0", "o/r#2"]
    assert clean_local_favourites(raw) == ["o/r#2", "o/r#1"]


def test_clean_local_favourites_accepts_tuple() -> None:
    assert clean_local_favourites(("a/b#1", "a/b#2")) == ["a/b#1", "a/b#2"]


def test_local_favourite_keys_use_the_registry_spelling() -> None:
    keys = local_favourite_keys(_settings("OWNER/Repo#5"), make_registry("repo"))
    assert keys == {("owner/repo", 5)}


def test_local_favourite_keys_skip_unknown_repo_and_malformed_entry() -> None:
    settings = _settings("owner/gone#1", "bad", 7, "owner/repo#0", "owner/repo#2")
    assert local_favourite_keys(settings, make_registry("repo")) == {("owner/repo", 2)}


def test_local_favourite_keys_casefolded_duplicates_give_one_key() -> None:
    settings = _settings("owner/repo#3", "Owner/Repo#3", "OWNER/REPO#3")
    assert local_favourite_keys(settings, make_registry("repo")) == {("owner/repo", 3)}


def test_local_favourite_keys_non_list_is_empty() -> None:
    settings = Settings({"favourites": {"local": "owner/repo#1"}})
    assert not local_favourite_keys(settings, make_registry("repo"))
