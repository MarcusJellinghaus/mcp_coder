"""Tests for ``hub.core.watch.run_state``: the run folder of an epic."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mcp_coder.hub.core.watch.run_state import (
    Handoff,
    RunConfig,
    RunConfigReader,
    parse_entry,
    parse_run_config,
    run_dir,
    write_status,
)

REPO = "me/mcp_coder"
V = "version = 1\n"

CONTRACT_EXAMPLE = """\
version = 1
held = ["44"]
merge = true
merge_self = ["owner/repo#12"]
handoffs_done = [{ issue = "43", kind = "status-07" }]
added = ["owner/repo#9"]
declined = []
"""


class TestRunDir:
    """``run_dir``: short form for the checkout's repo, long form otherwise."""

    def test_same_repo(self) -> None:
        assert run_dir((REPO, 40), REPO) == Path(".scratch/epic_run_40")

    def test_same_repo_case_differs(self) -> None:
        assert run_dir((REPO, 40), "Me/MCP_Coder") == Path(".scratch/epic_run_40")

    def test_other_repo(self) -> None:
        assert run_dir(("owner/repo", 12), REPO) == Path(
            ".scratch/epic_run_owner_repo_12"
        )

    def test_no_checkout_remote(self) -> None:
        assert run_dir(("owner/repo", 12), None) == Path(
            ".scratch/epic_run_owner_repo_12"
        )


class TestParseEntry:
    """``parse_entry``: a bare number is in the epic's repo."""

    def test_bare_number(self) -> None:
        assert parse_entry("43", REPO) == (REPO, 43)

    def test_other_repo(self) -> None:
        assert parse_entry("owner/repo#12", REPO) == ("owner/repo", 12)

    @pytest.mark.parametrize("text", ["#12", "a#b", "12x", "", "owner#12"])
    def test_invalid(self, text: str) -> None:
        with pytest.raises(ValueError):
            parse_entry(text, REPO)


class TestParseRunConfig:
    """``parse_run_config``: the contract's fields; anything else is an error."""

    def test_contract_example(self) -> None:
        assert parse_run_config(CONTRACT_EXAMPLE, REPO) == RunConfig(
            held=frozenset({(REPO, 44)}),
            merge=True,
            merge_self=frozenset({("owner/repo", 12)}),
            handoffs_done=(Handoff((REPO, 43), "status-07"),),
            added=(("owner/repo", 9),),
            declined=frozenset(),
        )

    def test_version_only(self) -> None:
        assert parse_run_config(V, REPO) == RunConfig()

    def test_empty_text_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="no version"):
            parse_run_config("", REPO)

    def test_no_version_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="no version"):
            parse_run_config('held = ["44"]\n', REPO)

    @pytest.mark.parametrize(
        "text", ["version = 2\n", 'version = "1"\n', "version = true\n"]
    )
    def test_unsupported_version(self, text: str) -> None:
        with pytest.raises(ValueError, match="unsupported version"):
            parse_run_config(text, REPO)

    def test_merge_absent(self) -> None:
        assert parse_run_config(V + 'held = ["44"]\n', REPO).merge is None

    def test_merge_false(self) -> None:
        assert parse_run_config(V + "merge = false\n", REPO).merge is False

    def test_added_keeps_file_order(self) -> None:
        config = parse_run_config(V + 'added = ["9", "owner/repo#3", "2"]\n', REPO)
        assert config.added == ((REPO, 9), ("owner/repo", 3), (REPO, 2))

    @pytest.mark.parametrize(
        "text",
        [
            "unknown = 1\n",
            "held = 12\n",
            "held = [12]\n",
            'held = ["x"]\n',
            'merge = "yes"\n',
            "merge = 1\n",
            'handoffs_done = [{ issue = "43" }]\n',
            'handoffs_done = [{ kind = "status-07" }]\n',
            'handoffs_done = [{ issue = 43, kind = "status-07" }]\n',
            'handoffs_done = [{ issue = "43", kind = "status-07", x = 1 }]\n',
            'handoffs_done = ["43"]\n',
            'handoffs_done = { issue = "43", kind = "status-07" }\n',
            'held = ["4',
        ],
    )
    def test_invalid(self, text: str) -> None:
        with pytest.raises(ValueError):
            parse_run_config(V + text, REPO)

    def test_unknown_key_named(self) -> None:
        with pytest.raises(ValueError, match="unknown"):
            parse_run_config(V + "unknown = 1\n", REPO)


class TestRunConfigReader:
    """``RunConfigReader``: re-reads on an mtime change, keeps the last good values."""

    def test_missing_file(self, tmp_path: Path) -> None:
        reader = RunConfigReader(tmp_path / "run.toml", REPO)
        assert reader.read() is None
        assert reader.config == RunConfig()

    def test_valid_file(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        assert reader.read() is None
        assert reader.config.held == frozenset({(REPO, 44)})

    def test_unchanged_mtime_not_reread(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        reader.read()
        stat = path.stat()
        path.write_text(V + 'held = ["43"]\n', encoding="utf-8")
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        assert reader.read() is None
        assert reader.config.held == frozenset({(REPO, 44)})

    def test_broken_then_fixed(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        reader.read()
        good = reader.config

        _rewrite(path, V + 'held = ["4')
        note = reader.read()
        assert note is not None
        assert note.startswith("note: run.toml: ")
        assert note.endswith("; keeping the last good values")
        assert reader.config == good
        assert reader.read() is None
        assert reader.config == good

        _rewrite(path, V + 'held = ["43"]\nmerge = false\n')
        assert reader.read() is None
        assert reader.config == RunConfig(held=frozenset({(REPO, 43)}), merge=False)

    def test_deleted_keeps_the_last_good_values(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\nmerge = true\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        reader.read()
        good = reader.config

        path.unlink()
        assert reader.read() == "note: run.toml: missing; keeping the last good values"
        assert reader.config == good
        assert reader.read() is None
        assert reader.config == good

        path.write_text(V + 'held = ["43"]\n', encoding="utf-8")
        assert reader.read() is None
        assert reader.config == RunConfig(held=frozenset({(REPO, 43)}))

    @pytest.mark.parametrize("text", ["", 'held = ["43"]\n'])
    def test_empty_or_no_version_keeps_the_last_good_values(
        self, tmp_path: Path, text: str
    ) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        reader.read()
        good = reader.config

        _rewrite(path, text)
        note = reader.read()
        assert note is not None
        assert "no version" in note
        assert note.endswith("; keeping the last good values")
        assert reader.config == good

    @pytest.mark.parametrize("method", ["stat", "read_bytes"])
    def test_unreadable_file_keeps_the_last_good_values_and_retries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str
    ) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + 'held = ["44"]\n', encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        reader.read()
        good = reader.config

        _rewrite(path, V + 'held = ["43"]\n')
        original = getattr(Path, method)
        failing = True

        def flaky(self: Path, *args: object, **kwargs: object) -> object:
            if failing and self == path:
                raise PermissionError("delete pending")
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Path, method, flaky)
        assert reader.read() is None
        assert reader.config == good

        failing = False
        assert reader.read() is None
        assert reader.config == RunConfig(held=frozenset({(REPO, 43)}))

    def test_wrong_type_note(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_text(V + "held = 12\n", encoding="utf-8")
        reader = RunConfigReader(path, REPO)
        note = reader.read()
        assert note is not None
        assert "held" in note
        assert reader.config == RunConfig()

    def test_not_utf8_note(self, tmp_path: Path) -> None:
        path = tmp_path / "run.toml"
        path.write_bytes(V.encode() + b'held = ["\xff"]\n')
        reader = RunConfigReader(path, REPO)
        assert reader.read() is not None
        assert reader.config == RunConfig()


def _rewrite(path: Path, text: str) -> None:
    """Write ``text`` and move the mtime forward, so the change is always seen."""
    old = path.stat().st_mtime_ns
    path.write_text(text, encoding="utf-8")
    new = old + 1_000_000_000
    os.utime(path, ns=(new, new))


class TestWriteStatus:
    """``write_status``: replace the file through ``<name>.tmp``; ``False`` on failure."""

    def test_writes_the_text(self, tmp_path: Path) -> None:
        folder = tmp_path / "run"
        folder.mkdir()
        path = folder / "status.md"
        assert write_status(path, "# one\n")
        assert write_status(path, "# two\n")
        assert path.read_bytes() == b"# two\n"
        assert [p.name for p in folder.iterdir()] == ["status.md"]

    def test_target_is_a_directory(self, tmp_path: Path) -> None:
        path = tmp_path / "status.md"
        path.mkdir()
        assert not write_status(path, "# text\n")
        assert path.is_dir()
