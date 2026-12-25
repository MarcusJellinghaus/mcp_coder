"""Tests for the FILE ACCESS section: reference lookup, rows and verify wiring."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify import file_access
from mcp_coder.cli.commands.verify.file_access import _print_file_access_section
from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.mcp_workspace import verify_file_access
from tests.cli.commands.verify.conftest import (
    _assert_section_aligned,
    fake_probes,
    run_verify,
    run_verify_err_sections,
)

_SYMBOLS = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}


def _write_mcp_json(path: Path, data: Any) -> str:
    """Write *data* as ``.mcp.json`` under *path*; return the file path."""
    mcp_json = path / ".mcp.json"
    mcp_json.write_text(json.dumps(data), encoding="utf-8")
    return str(mcp_json)


def _workspace_server(*args: str) -> dict[str, Any]:
    """An ``.mcp.json`` document with one mcp-workspace server using *args*."""
    return {"mcpServers": {"mcp-workspace": {"command": "x", "args": list(args)}}}


def _squash(text: str) -> str:
    """Collapse runs of whitespace, so rows compare independent of padding."""
    return " ".join(text.split())


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """Workspace directory, a sibling of the reference directories."""
    ws = tmp_path / "ws"
    ws.mkdir()
    return ws


def _ref_dir(tmp_path: Path, name: str, rules: str | None = None) -> Path:
    """Create a reference directory, optionally with a rules file."""
    ref = tmp_path / name
    ref.mkdir()
    if rules is not None:
        (ref / ".mcp-file-access").write_text(rules, encoding="utf-8")
    return ref


class TestLookupReferenceProjects:
    """``_lookup_reference_projects`` reads the mcp-workspace server args."""

    def test_none_path(self, workspace: Path) -> None:
        assert file_access._lookup_reference_projects(workspace, None, None) == (
            [],
            [],
        )

    def test_missing_file(self, workspace: Path) -> None:
        missing = str(workspace / ".mcp.json")
        assert file_access._lookup_reference_projects(workspace, missing, None) == (
            [],
            [],
        )

    def test_malformed_json(self, workspace: Path) -> None:
        mcp_json = workspace / ".mcp.json"
        mcp_json.write_text("{not json", encoding="utf-8")
        assert file_access._lookup_reference_projects(
            workspace, str(mcp_json), None
        ) == ([], [])

    @pytest.mark.parametrize(
        "data",
        [
            [],
            {"mcpServers": []},
            {"mcpServers": {"other": {"args": ["--reference-project", "x"]}}},
            {"mcpServers": {"mcp-workspace": {"args": "--reference-project"}}},
            {"mcpServers": {"mcp-workspace": []}},
        ],
        ids=["not-object", "servers-list", "no-server", "args-str", "server-list"],
    )
    def test_no_usable_server(self, workspace: Path, data: Any) -> None:
        path = _write_mcp_json(workspace, data)
        assert file_access._lookup_reference_projects(workspace, path, None) == (
            [],
            [],
        )

    def test_separate_value_form(self, tmp_path: Path, workspace: Path) -> None:
        ref = _ref_dir(tmp_path, "a")
        path = _write_mcp_json(
            workspace, _workspace_server("--reference-project", f"name=a,path={ref}")
        )
        assert file_access._lookup_reference_projects(workspace, path, None) == (
            [("a", ref.resolve(), None)],
            [],
        )

    def test_equals_form_and_order(self, tmp_path: Path, workspace: Path) -> None:
        refs = [_ref_dir(tmp_path, n) for n in ("a", "b", "c")]
        path = _write_mcp_json(
            workspace,
            _workspace_server(
                "--reference-project",
                f"name=a,path={refs[0]}",
                f"--reference-project=name=b,path={refs[1]}",
                "--reference-project",
                f"name=c,path={refs[2]}",
            ),
        )
        accepted, rejected = file_access._lookup_reference_projects(
            workspace, path, None
        )
        assert accepted == [
            (n, r.resolve(), None) for n, r in zip("abc", refs, strict=True)
        ]
        assert rejected == []

    def test_placeholder_resolved(self, tmp_path: Path, workspace: Path) -> None:
        ref = _ref_dir(tmp_path, "a")
        path = _write_mcp_json(
            workspace,
            _workspace_server("--reference-project", "name=a,path=${REF_DIR}"),
        )
        assert file_access._lookup_reference_projects(
            workspace, path, {"REF_DIR": str(ref)}
        ) == ([("a", ref.resolve(), None)], [])

    def test_other_args_ignored(self, tmp_path: Path, workspace: Path) -> None:
        ref = _ref_dir(tmp_path, "a")
        path = _write_mcp_json(
            workspace,
            _workspace_server(
                "--project-dir",
                str(tmp_path / "elsewhere"),
                "--log-level",
                "DEBUG",
                "--reference-project",
                f"name=a,path={ref}",
            ),
        )
        assert file_access._lookup_reference_projects(workspace, path, None) == (
            [("a", ref.resolve(), None)],
            [],
        )

    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("https://github.com/Owner/Repo.git", "Owner/Repo"),
            ("git@github.com:owner/repo.git", "owner/repo"),
            ("https://user:token@github.com/o/r.git", "o/r"),
            ("ssh://host/x", None),
        ],
        ids=["https", "ssh", "credentials", "unparseable"],
    )
    def test_url_gives_owner_repo(
        self, tmp_path: Path, workspace: Path, url: str, expected: str | None
    ) -> None:
        ref = _ref_dir(tmp_path, "a")
        path = _write_mcp_json(
            workspace,
            _workspace_server("--reference-project", f"name=a,path={ref},url={url}"),
        )
        accepted, rejected = file_access._lookup_reference_projects(
            workspace, path, None
        )
        assert accepted == [("a", ref.resolve(), expected)]
        assert rejected == []
        assert url not in repr(accepted)

    def test_missing_path_without_url_rejected(
        self, tmp_path: Path, workspace: Path
    ) -> None:
        path = _write_mcp_json(
            workspace,
            _workspace_server(
                "--reference-project", f"name=a,path={tmp_path / 'missing'}"
            ),
        )
        assert file_access._lookup_reference_projects(workspace, path, None) == (
            [],
            [("a", "path not found")],
        )

    def test_same_directory_as_workspace_rejected(self, workspace: Path) -> None:
        path = _write_mcp_json(
            workspace,
            _workspace_server("--reference-project", f"name=a,path={workspace}"),
        )
        assert file_access._lookup_reference_projects(workspace, path, None) == (
            [],
            [("a", "same directory as workspace")],
        )


@pytest.fixture
def lookup() -> MagicMock:
    """Reference-project lookup stand-in; no references by default."""
    return MagicMock(return_value=([], []))


def _section(
    workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
) -> tuple[bool, str]:
    """Run the FILE ACCESS printer; return "no [ERR] row" and the printed text.

    Uses the real ``verify_file_access`` and *lookup* for the references.
    """
    out = RecordingSectionBuilder()
    _print_file_access_section(
        workspace,
        "/fake/.mcp.json",
        {},
        _SYMBOLS,
        out,
        verify_file_access=verify_file_access,
        lookup=lookup,
    )
    return not out.failed, capsys.readouterr().out


def _rows(text: str) -> list[str]:
    """Marker-bearing lines, whitespace-squashed."""
    return [
        _squash(line)
        for line in text.splitlines()
        if any(m in line for m in _SYMBOLS.values())
    ]


class TestPrintFileAccessSection:
    """``_print_file_access_section`` renders the mcp-workspace verify rows."""

    def test_workspace_without_rules_file(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        ok, text = _section(workspace, capsys, lookup)
        assert ok is True
        assert "=== FILE ACCESS" in text
        assert _rows(text) == ["workspace [OK] absent - gitignore only"]

    def test_workspace_valid_rules(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        (workspace / ".mcp-file-access").write_text(
            "read-write /.scratch/\n", encoding="utf-8"
        )
        ok, text = _section(workspace, capsys, lookup)
        assert ok is True
        assert _rows(text) == ["workspace [OK] 1 rules"]

    def test_workspace_invalid_rules(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        (workspace / ".mcp-file-access").write_text("writable /x\n", encoding="utf-8")
        ok, text = _section(workspace, capsys, lookup)
        assert ok is False
        assert _squash(text).count("workspace [ERR] invalid (") == 1

    def test_accepted_ref_valid_rules(
        self,
        tmp_path: Path,
        workspace: Path,
        capsys: pytest.CaptureFixture[str],
        lookup: MagicMock,
    ) -> None:
        ref = _ref_dir(tmp_path, "ref", "read-write /.scratch/\n")
        lookup.return_value = ([("myref", ref, None)], [])
        ok, text = _section(workspace, capsys, lookup)
        assert ok is True
        assert _rows(text)[1] == "myref [OK] 1 rules"

    def test_accepted_ref_invalid_rules(
        self,
        tmp_path: Path,
        workspace: Path,
        capsys: pytest.CaptureFixture[str],
        lookup: MagicMock,
    ) -> None:
        ref = _ref_dir(tmp_path, "ref", "writable /x\n")
        lookup.return_value = ([("myref", ref, None)], [])
        ok, text = _section(workspace, capsys, lookup)
        assert ok is False
        assert "myref [ERR] invalid (" in _squash(text)

    def test_accepted_ref_missing_path(
        self,
        tmp_path: Path,
        workspace: Path,
        capsys: pytest.CaptureFixture[str],
        lookup: MagicMock,
    ) -> None:
        lookup.return_value = ([("gone", tmp_path / "missing", None)], [])
        ok, text = _section(workspace, capsys, lookup)
        assert ok is True
        assert _rows(text)[1] == "gone [WARN] path not found"

    def test_rejected_ref(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        lookup.return_value = ([], [("bad", "missing path")])
        ok, text = _section(workspace, capsys, lookup)
        assert ok is False
        assert _rows(text)[1] == "bad [ERR] rejected: missing path"

    def test_lookup_raises(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        lookup.side_effect = ValueError("URL mismatch")
        ok, text = _section(workspace, capsys, lookup)
        assert ok is False
        assert _rows(text) == [
            "workspace [OK] absent - gitignore only",
            "reference projects [ERR] URL mismatch",
        ]

    def test_returns_accepted(
        self,
        tmp_path: Path,
        workspace: Path,
        capsys: pytest.CaptureFixture[str],
        lookup: MagicMock,
    ) -> None:
        ref = _ref_dir(tmp_path, "ref")
        accepted = [("myref", ref, "o/r"), ("gone", tmp_path / "missing", None)]
        lookup.return_value = (accepted, [("bad", "missing path")])
        result = _print_file_access_section(
            workspace,
            "/fake/.mcp.json",
            {},
            _SYMBOLS,
            RecordingSectionBuilder(),
            verify_file_access=verify_file_access,
            lookup=lookup,
        )
        capsys.readouterr()
        assert result == accepted

    def test_returns_empty_when_lookup_raises(
        self, workspace: Path, capsys: pytest.CaptureFixture[str], lookup: MagicMock
    ) -> None:
        lookup.side_effect = ValueError("URL mismatch")
        result = _print_file_access_section(
            workspace,
            "/fake/.mcp.json",
            {},
            _SYMBOLS,
            RecordingSectionBuilder(),
            verify_file_access=verify_file_access,
            lookup=lookup,
        )
        capsys.readouterr()
        assert result == []

    def test_order_and_alignment(
        self,
        tmp_path: Path,
        workspace: Path,
        capsys: pytest.CaptureFixture[str],
        lookup: MagicMock,
    ) -> None:
        second = _ref_dir(tmp_path, "second", "read-write /.scratch/\n")
        first = _ref_dir(tmp_path, "first")
        lookup.return_value = (
            [
                ("zeta", second, "o/zeta"),
                ("alpha", first, None),
                ("gone", tmp_path / "missing", None),
            ],
            [("bad", "missing path")],
        )
        ok, text = _section(workspace, capsys, lookup)
        assert ok is False
        assert [row.split()[0] for row in _rows(text)] == [
            "workspace",
            "zeta",
            "alpha",
            "gone",
            "bad",
        ]
        assert _assert_section_aligned(text) == 5


class TestExecuteVerifyFileAccess:
    """verify prints FILE ACCESS and feeds it into the exit code."""

    def test_section_order(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        run_verify(fake_probes(), project_dir=str(tmp_path))
        lines = capsys.readouterr().out.splitlines()

        def _header(prefix: str) -> int:
            return next(i for i, line in enumerate(lines) if line.startswith(prefix))

        assert (
            _header("=== PROJECT ") < _header("=== FILE ACCESS ") < _header("=== GIT ")
        )

    def test_rejected_reference_exits_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        lookup = MagicMock(return_value=([], [("bad", "missing path")]))
        probes = fake_probes(lookup_reference_projects=lookup)
        assert run_verify_err_sections(probes, tmp_path, capsys) == (
            1,
            {"FILE ACCESS"},
        )

    def test_missing_reference_path_exits_0(self, tmp_path: Path) -> None:
        lookup = MagicMock(return_value=([("gone", tmp_path / "missing", None)], []))
        probes = fake_probes(lookup_reference_projects=lookup)
        assert run_verify(probes, project_dir=str(tmp_path)) == 0

    def test_lookup_arguments(self, tmp_path: Path) -> None:
        mcp_json = _write_mcp_json(tmp_path, {"mcpServers": {"x": {"command": "x"}}})
        lookup = MagicMock(return_value=([], []))
        probes = fake_probes(
            lookup_reference_projects=lookup,
            resolve_mcp_config_path=MagicMock(return_value=mcp_json),
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
        )
        run_verify(probes, project_dir=str(tmp_path))
        lookup.assert_called_once_with(tmp_path.resolve(), mcp_json, {"K": "V"})
