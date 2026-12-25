"""Tests for the COORDINATOR section of the verify command."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.coordinator_section import (
    print_coordinator_section,
)
from mcp_coder.cli.commands.verify.file_access import AcceptedReference
from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.utils.repo_config import RepoSection, RepoSectionNotFoundError

from .conftest import _assert_section_aligned, fake_probes, run_verify

_WARN_TEXT = (
    "[WARN] no [coordinator.repos.*] section for {full}: "
    "not watched, merged or dispatched"
)


def _sections(**by_full_name: str) -> MagicMock:
    """A ``resolve_repo_section`` fake: owner/repo -> section name, else not found."""

    def _resolve(full: str) -> RepoSection:
        if full not in by_full_name:
            raise RepoSectionNotFoundError(f"no section for {full}")
        return RepoSection(
            name=by_full_name[full],
            repo_url=f"https://github.com/{full}",
            executor_job_path=None,
        )

    return MagicMock(side_effect=_resolve)


def _origin(full: str) -> MagicMock:
    """A ``repository_identifier`` fake returning *full* as origin."""
    return MagicMock(
        return_value=RepoIdentifier.from_repo_url(f"https://github.com/{full}")
    )


def _run(
    capsys: pytest.CaptureFixture[str],
    references: list[AcceptedReference] | None = None,
    **overrides: Any,
) -> str:
    """Print the section with *overrides* on enabled probes; return the output."""
    probes = fake_probes(
        **{"has_repo_sections": MagicMock(return_value=True), **overrides}
    )
    with RecordingSectionBuilder() as out:
        print_coordinator_section(Path("/work"), references or [], probes, out)
    return capsys.readouterr().out


def _flat(output: str) -> str:
    """*output* with every whitespace run collapsed to one space."""
    return " ".join(output.split())


def test_match_prints_ok_row(capsys: pytest.CaptureFixture[str]) -> None:
    """A matching section prints ``[OK] section <name>``, looked up by owner/repo."""
    resolve = _sections(**{"o/r": "mcp_coder"})
    output = _run(
        capsys, repository_identifier=_origin("o/r"), resolve_repo_section=resolve
    )
    assert "=== COORDINATOR" in output
    assert "this repo [OK] section mcp_coder" in _flat(output)
    resolve.assert_called_once_with("o/r")


def test_no_match_prints_warning(capsys: pytest.CaptureFixture[str]) -> None:
    """No matching section prints the not-watched warning."""
    output = _run(capsys, repository_identifier=_origin("o/r"))
    assert _WARN_TEXT.format(full="o/r") in _flat(output)


def test_order_and_alignment(capsys: pytest.CaptureFixture[str]) -> None:
    """``this repo`` first, then references in list order; rows aligned."""
    references: list[AcceptedReference] = [
        ("zeta", Path("/z"), "o/zeta"),
        ("alpha-reference-with-long-name", Path("/a"), "o/alpha"),
    ]
    output = _run(
        capsys,
        references,
        repository_identifier=_origin("o/r"),
        resolve_repo_section=_sections(**{"o/r": "main", "o/zeta": "zeta"}),
    )
    rows = [
        line.strip()
        for line in output.splitlines()
        if "[OK]" in line or "[WARN]" in line
    ]
    assert [row.split(" [")[0].strip() for row in rows] == [
        "this repo",
        "zeta",
        "alpha-reference-with-long-name",
    ]
    assert _assert_section_aligned(output) == 3


def test_all_sections_present_no_warning(capsys: pytest.CaptureFixture[str]) -> None:
    """Every target has a section: no ``[WARN]`` row."""
    output = _run(
        capsys,
        [("ref", Path("/ref"), "o/ref")],
        repository_identifier=_origin("o/r"),
        resolve_repo_section=_sections(**{"o/r": "main", "o/ref": "ref"}),
    )
    assert "[WARN]" not in output
    assert output.count("[OK]") == 2


def test_targets_without_owner_repo_get_no_row(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Origin None: no ``this repo`` row; a reference without owner/repo: no row."""
    output = _run(
        capsys,
        [("unknown", Path("/u"), None), ("known", Path("/k"), "o/known")],
    )
    assert "this repo" not in output
    assert "unknown" not in output
    assert _WARN_TEXT.format(full="o/known") in _flat(output)


def test_no_references_only_this_repo(capsys: pytest.CaptureFixture[str]) -> None:
    """Without references only the ``this repo`` row is printed."""
    output = _run(capsys, repository_identifier=_origin("o/r"))
    assert _assert_section_aligned(output) == 1
    assert "this repo" in output


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "has_repo_sections": MagicMock(return_value=False),
            "repository_identifier": _origin("o/r"),
        },
        {},
        {"has_repo_sections": MagicMock(side_effect=ValueError("broken config"))},
        {
            "repository_identifier": _origin("o/r"),
            "resolve_repo_section": MagicMock(side_effect=ValueError("broken")),
        },
    ],
    ids=["no-sections", "no-rows", "has-sections-raises", "resolve-raises"],
)
def test_no_section_printed(
    capsys: pytest.CaptureFixture[str], overrides: dict[str, Any]
) -> None:
    """No section without sections, without rows, or on a broken config."""
    assert _run(capsys, **overrides) == ""


class TestWiring:
    """``_run_verify`` prints COORDINATOR from the FILE ACCESS references."""

    def test_references_reused(self, capsys: pytest.CaptureFixture[str]) -> None:
        """The lookup's references produce rows; the lookup runs once."""
        lookup = MagicMock(return_value=([("ref", Path("/nowhere"), "o/r")], []))
        probes = fake_probes(
            lookup_reference_projects=lookup,
            has_repo_sections=MagicMock(return_value=True),
        )
        run_verify(probes)
        output = capsys.readouterr().out
        coordinator = output.split("=== COORDINATOR", 1)[1]
        assert _WARN_TEXT.format(full="o/r") in _flat(coordinator)
        assert lookup.call_count == 1

    def test_before_jenkins(self, capsys: pytest.CaptureFixture[str]) -> None:
        """The COORDINATOR header comes before JENKINS."""
        jenkins = {"server": {"ok": True, "value": "reachable"}, "overall_ok": True}
        probes = fake_probes(
            verify_jenkins=MagicMock(return_value=(jenkins, {})),
            has_repo_sections=MagicMock(return_value=True),
            repository_identifier=_origin("o/r"),
        )
        run_verify(probes)
        output = capsys.readouterr().out
        assert "=== JENKINS " in output
        assert output.index("=== COORDINATOR") < output.index("=== JENKINS ")

    def test_printed_without_jenkins(self, capsys: pytest.CaptureFixture[str]) -> None:
        """COORDINATOR is printed when JENKINS is absent."""
        probes = fake_probes(
            has_repo_sections=MagicMock(return_value=True),
            repository_identifier=_origin("o/r"),
        )
        run_verify(probes)
        output = capsys.readouterr().out
        assert "=== COORDINATOR" in output
        assert "=== JENKINS" not in output

    def test_warning_keeps_exit_code_zero(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A ``[WARN]`` row leaves the exit code at 0."""
        probes = fake_probes(
            has_repo_sections=MagicMock(return_value=True),
            repository_identifier=_origin("o/r"),
        )
        assert run_verify(probes) == 0
        assert "[WARN] no [coordinator.repos.*]" in _flat(capsys.readouterr().out)
