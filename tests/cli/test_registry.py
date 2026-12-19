"""Tests for the CLI command registry."""

import argparse
import inspect

import pytest

from mcp_coder.cli.registry import (
    COMMANDS,
    ENTRIES,
    HELP_CATEGORIES,
    CommandEntry,
    command_name,
    entry_for,
    load,
)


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


class TestTargets:
    """Handler and validate targets point at callables with the right signature."""

    @pytest.mark.parametrize(
        "entry", [e for e in COMMANDS if e.handler], ids=lambda e: e.name
    )
    def test_handler_loads_and_takes_args(self, entry: CommandEntry) -> None:
        """Handlers take ``args``, plus ``ctx`` for entries with a context."""
        assert entry.handler is not None
        handler = load(entry.handler)
        assert callable(handler)
        expected = ["args", "ctx"] if entry.context else ["args"]
        assert list(inspect.signature(handler).parameters) == expected

    def test_only_leaves_have_a_context(self) -> None:
        """Context entries are leaves; each workflow command names its resolver."""
        for entry in COMMANDS:
            if entry.context:
                assert entry.kind == "leaf", entry.name
        for name in (
            "analyse-issue",
            "create-plan",
            "implement",
            "review-plan",
            "review-implementation",
            "create-pr",
            "fix-ci",
        ):
            assert ENTRIES[name].context == "workflow", name
        assert ENTRIES["fix-conflict"].context == "fix-conflict"

    def test_auto_merge_only_on_create_pr_and_fix_ci(self) -> None:
        """Only create-pr and fix-ci resolve --auto-merge, both with a context."""
        auto_merge = {entry.name for entry in COMMANDS if entry.auto_merge}
        assert auto_merge == {"create-pr", "fix-ci"}
        for name in auto_merge:
            assert ENTRIES[name].context == "workflow"

    @pytest.mark.parametrize(
        "entry", [e for e in COMMANDS if e.validate], ids=lambda e: e.name
    )
    def test_validate_loads_and_takes_args_parser(self, entry: CommandEntry) -> None:
        """Every validate target loads and takes ``args`` and ``parser``."""
        assert entry.validate is not None
        validate = load(entry.validate)
        assert callable(validate)
        assert list(inspect.signature(validate).parameters) == ["args", "parser"]

    @pytest.mark.parametrize(
        "entry", [e for e in COMMANDS if e.configure], ids=lambda e: e.name
    )
    def test_configure_loads_and_takes_parser(self, entry: CommandEntry) -> None:
        """Every configure target loads and takes exactly ``parser``."""
        assert entry.configure is not None
        configure = load(entry.configure)
        assert callable(configure)
        assert list(inspect.signature(configure).parameters) == ["parser"]

    def test_leaves_except_help_configure(self) -> None:
        """Every leaf but help names a configure target; groups do not."""
        for entry in COMMANDS:
            if entry.kind == "leaf" and entry.name != "help":
                assert entry.configure, entry.name
            else:
                assert entry.configure is None, entry.name

    def test_groups_have_subcommands_help(self) -> None:
        """Groups carry the help text of their subcommand list."""
        for entry in COMMANDS:
            if entry.kind == "group":
                assert entry.subcommands_help, entry.name
            else:
                assert entry.subcommands_help is None, entry.name

    def test_only_help_and_vscodeclaude_status_use_default_formatter(self) -> None:
        """All leaves but help and vscodeclaude status use the wide formatter."""
        narrow = [e.name for e in COMMANDS if e.kind == "leaf" and not e.wide_help]
        assert narrow == ["help", "vscodeclaude status"]

    def test_only_init_and_watch_validate(self) -> None:
        """The init and watch entries are the only ones with a validate hook."""
        assert [e.name for e in COMMANDS if e.validate] == ["init", "watch"]

    def test_groups_have_no_handler_and_an_error(self) -> None:
        """Groups carry a required_error instead of a handler."""
        groups = [e for e in COMMANDS if e.kind == "group"]
        assert groups
        for entry in groups:
            assert entry.handler is None, entry.name
            assert entry.required_error, entry.name

    def test_leaves_have_a_handler(self) -> None:
        """Every leaf, help included, has a handler and no group texts."""
        for entry in COMMANDS:
            if entry.kind == "leaf":
                assert entry.handler, entry.name
                assert entry.required_error is None, entry.name
                assert entry.required_debug is None, entry.name

    def test_only_coordinator_defaults_to_info(self) -> None:
        """The coordinator defaults to INFO, every other entry to OUTPUT."""
        levels = {e.name: e.log_level for e in COMMANDS}
        assert levels.pop("coordinator") == "INFO"
        assert set(levels.values()) == {"OUTPUT"}


class TestCommandName:
    """Tests for command_name."""

    @pytest.mark.parametrize(
        ("namespace", "expected"),
        [
            (
                argparse.Namespace(
                    command="vscodeclaude", vscodeclaude_subcommand="launch"
                ),
                "vscodeclaude launch",
            ),
            (
                argparse.Namespace(command="gh-tool", gh_tool_subcommand="set-status"),
                "gh-tool set-status",
            ),
            (argparse.Namespace(command="commit"), "commit"),
            (argparse.Namespace(command="coordinator"), "coordinator"),
            (argparse.Namespace(command="issue-timeline"), "issue-timeline"),
        ],
    )
    def test_command_name(self, namespace: argparse.Namespace, expected: str) -> None:
        """command_name returns the registry name of the parsed command."""
        result = command_name(namespace)
        assert result == expected
        assert result in ENTRIES
        assert ENTRIES[result].kind == "leaf"

    def test_group_without_subcommand(self) -> None:
        """A group without subcommand gives the group name."""
        args = argparse.Namespace(command="check", check_subcommand=None)
        assert command_name(args) == "check"

    def test_no_command(self) -> None:
        """Without a command there is no name."""
        assert command_name(argparse.Namespace(command=None)) is None


class TestEntryFor:
    """Tests for entry_for."""

    def test_no_command_gives_help(self) -> None:
        """No command maps to the hidden help entry."""
        assert entry_for(argparse.Namespace(command=None)) is ENTRIES["help"]

    def test_group_without_subcommand_gives_group(self) -> None:
        """A group without subcommand maps to the group entry."""
        args = argparse.Namespace(command="gh-tool", gh_tool_subcommand=None)
        assert entry_for(args) is ENTRIES["gh-tool"]

    def test_leaf(self) -> None:
        """A subcommand maps to its leaf entry."""
        args = argparse.Namespace(command="check", check_subcommand="file-size")
        assert entry_for(args) is ENTRIES["check file-size"]
