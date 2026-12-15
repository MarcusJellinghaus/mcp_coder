"""Tests for the CLI command registry."""

from mcp_coder.cli.registry import COMMANDS, ENTRIES, HELP_CATEGORIES


def test_names_are_unique() -> None:
    """Every entry has its own display name."""
    names = [entry.name for entry in COMMANDS]
    assert len(names) == len(set(names))


def test_entries_maps_every_command() -> None:
    """ENTRIES holds every command under its name."""
    assert list(ENTRIES) == [entry.name for entry in COMMANDS]
    for entry in COMMANDS:
        assert ENTRIES[entry.name] is entry


def test_subcommand_group_comes_first() -> None:
    """A leaf named '<group> <sub>' follows its group entry in COMMANDS."""
    seen_groups: set[str] = set()
    for entry in COMMANDS:
        if entry.kind == "group":
            seen_groups.add(entry.name)
        elif " " in entry.name:
            group = entry.name.split(" ", 1)[0]
            assert group in seen_groups, f"{entry.name} precedes group {group}"


def test_only_help_is_hidden() -> None:
    """Exactly one entry is hidden: the help command."""
    hidden = [entry.name for entry in COMMANDS if entry.hidden]
    assert hidden == ["help"]


def test_help_categories_list_every_visible_leaf_once() -> None:
    """HELP_CATEGORIES has the four titles and lists each visible leaf once."""
    assert [title for title, _ in HELP_CATEGORIES] == [
        "SETUP",
        "BACKGROUND DEVELOPMENT",
        "INTERACTIVE DEVELOPMENT",
        "TOOLS",
    ]
    listed = [name for _, names in HELP_CATEGORIES for name in names]
    visible_leaves = [
        entry.name for entry in COMMANDS if entry.kind == "leaf" and not entry.hidden
    ]
    assert len(listed) == len(set(listed))
    assert set(listed) == set(visible_leaves)
    groups = {entry.name for entry in COMMANDS if entry.kind == "group"}
    assert not groups & set(listed)
