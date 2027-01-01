"""Tests for the stamping split of the apply step and the slot count.

``stamp_inactive_since`` writes/clears ``inactive_since`` and saves only on a
change; ``apply_assessments`` appends an audit run block only when the caller
acted or a stamp changed; ``occupied_count`` counts active and within-grace
sessions.
"""

import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.workflows.vscodeclaude.assessment import (
    apply_assessments,
    occupied_count,
    stamp_inactive_since,
)
from mcp_coder.workflows.vscodeclaude.assessment_layers import assess_session
from mcp_coder.workflows.vscodeclaude.types import SessionAssessment, WindowCheck
from tests.workflows.vscodeclaude.conftest import (
    make_issue_facts,
    make_session_at,
    make_signals,
)

_LOAD = "mcp_coder.workflows.vscodeclaude.assessment.load_sessions"
_SAVE = "mcp_coder.workflows.vscodeclaude.assessment.save_sessions"
_AUDIT_PATH = "mcp_coder.workflows.vscodeclaude.audit.get_audit_file_path"
_OLD_STAMP = "2026-01-01T00:00:00+00:00"


def _assess(
    folder: str,
    *,
    active: bool,
    within_grace: bool = False,
    window_check: WindowCheck | None = None,
) -> SessionAssessment:
    """Assess one session as active (title match) or inactive (no match)."""
    return assess_session(
        folder=folder,
        signals=make_signals(
            folder_exists=True,
            title_match=active,
            within_grace=within_grace,
            window_check=window_check,
        ),
        issue_facts=make_issue_facts(),
        git_status="Clean",
        directory_empty=False,
        prior_last_active=None,
    )


def _runs(audit_file: Path) -> list[dict[str, object]]:
    if not audit_file.exists():
        return []
    runs: list[dict[str, object]] = json.loads(audit_file.read_text(encoding="utf-8"))[
        "runs"
    ]
    return runs


@pytest.fixture
def audit_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "vscodeclaude_audit.json"
    monkeypatch.setattr(_AUDIT_PATH, lambda: path)
    return path


class TestApplyAssessmentsAuditOnChange:
    """apply_assessments appends a run block when the caller acted or a stamp changed."""

    @pytest.mark.parametrize(
        ("active", "stamp", "expected_runs"),
        [
            (False, None, 1),  # stamp written
            (True, _OLD_STAMP, 1),  # stamp cleared
            (False, _OLD_STAMP, 0),  # stamp kept: no change
            (True, None, 0),  # nothing to stamp
        ],
    )
    @patch(_SAVE)
    @patch(_LOAD)
    def test_without_write_audit_appends_only_on_stamp_change(
        self,
        mock_load: Mock,
        mock_save: Mock,
        audit_file: Path,
        active: bool,
        stamp: str | None,
        expected_runs: int,
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        if stamp is not None:
            session["inactive_since"] = stamp
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        changed = apply_assessments(
            {"C:/work/a": _assess("C:/work/a", active=active)},
            [session],
            write_audit=False,
        )

        assert changed is (expected_runs == 1)
        assert len(_runs(audit_file)) == expected_runs

    @patch(_SAVE)
    @patch(_LOAD)
    def test_write_audit_appends_without_stamp_change(
        self, mock_load: Mock, mock_save: Mock, audit_file: Path
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        session["inactive_since"] = _OLD_STAMP
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        changed = apply_assessments(
            {"C:/work/a": _assess("C:/work/a", active=False)},
            [session],
            write_audit=True,
        )

        assert changed is False
        assert len(_runs(audit_file)) == 1

    @patch(_SAVE)
    @patch(_LOAD)
    def test_excluded_folder_still_audited(
        self, mock_load: Mock, mock_save: Mock, audit_file: Path
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        changed = apply_assessments(
            {"C:/work/a": _assess("C:/work/a", active=False)},
            [session],
            write_audit=True,
            exclude={"C:/work/a"},
        )

        assert changed is False
        assert "inactive_since" not in session
        runs = _runs(audit_file)
        records = runs[0]["records"]
        assert isinstance(records, list)
        assert [r["issue_number"] for r in records] == [1]


class TestStampInactiveSince:
    """stamp_inactive_since reports stamp changes and saves only on change."""

    @patch(_SAVE)
    @patch(_LOAD)
    def test_stamping_returns_true(self, mock_load: Mock, mock_save: Mock) -> None:
        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert stamp_inactive_since({"C:/work/a": _assess("C:/work/a", active=False)})
        assert "inactive_since" in session
        mock_save.assert_called_once()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_clearing_returns_true(self, mock_load: Mock, mock_save: Mock) -> None:
        session = make_session_at("C:/work/a", 1)
        session["inactive_since"] = _OLD_STAMP
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert stamp_inactive_since({"C:/work/a": _assess("C:/work/a", active=True)})
        assert "inactive_since" not in session
        mock_save.assert_called_once()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_only_last_active_change_saves_and_returns_false(
        self, mock_load: Mock, mock_save: Mock
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert not stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=True)}
        )
        assert session["last_active"] is True
        mock_save.assert_called_once()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_no_change_skips_save(self, mock_load: Mock, mock_save: Mock) -> None:
        session = make_session_at("C:/work/a", 1)
        session["last_active"] = False
        session["last_active_rule"] = "no_match"
        session["inactive_since"] = _OLD_STAMP
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert not stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=False)}
        )
        assert session["inactive_since"] == _OLD_STAMP
        mock_save.assert_not_called()

    @pytest.mark.parametrize("excluded", ["C:/work/a", str(Path("C:/work/a"))])
    @patch(_SAVE)
    @patch(_LOAD)
    def test_excluded_folder_left_untouched(
        self, mock_load: Mock, mock_save: Mock, excluded: str
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        changed = stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=False)}, exclude={excluded}
        )

        assert changed is False
        assert "inactive_since" not in session
        assert session["last_active"] is None
        mock_save.assert_not_called()


class TestStampWindowCheck:
    """A "can't tell" window check freezes the stamps of a closed session."""

    @pytest.mark.parametrize("stamp", [None, _OLD_STAMP])
    @patch(_SAVE)
    @patch(_LOAD)
    def test_closed_cant_tell_leaves_session_unchanged(
        self, mock_load: Mock, mock_save: Mock, stamp: str | None
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        session["last_active"] = True
        if stamp is not None:
            session["inactive_since"] = stamp
        before = dict(session)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert not stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=False, window_check="cant_tell")}
        )
        assert session == before
        mock_save.assert_not_called()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_active_cant_tell_clears_stamp(
        self, mock_load: Mock, mock_save: Mock
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        session["inactive_since"] = _OLD_STAMP
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=True, window_check="cant_tell")}
        )
        assert "inactive_since" not in session

    @pytest.mark.parametrize("window_check", [None, "closed", "possibly_open"])
    @patch(_SAVE)
    @patch(_LOAD)
    def test_other_results_still_stamp(
        self, mock_load: Mock, mock_save: Mock, window_check: WindowCheck | None
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assert stamp_inactive_since(
            {"C:/work/a": _assess("C:/work/a", active=False, window_check=window_check)}
        )
        assert "inactive_since" in session


class TestOccupiedCount:
    """occupied_count counts active and within-grace sessions."""

    @pytest.mark.parametrize(
        ("active", "within_grace", "expected"),
        [(True, False, 1), (False, True, 1), (False, False, 0)],
    )
    def test_counts_active_and_within_grace(
        self, active: bool, within_grace: bool, expected: int
    ) -> None:
        assessment = _assess("C:/work/a", active=active, within_grace=within_grace)

        assert occupied_count({"C:/work/a": assessment}) == expected

    def test_sums_over_sessions(self) -> None:
        assessments = {
            "C:/work/a": _assess("C:/work/a", active=True),
            "C:/work/b": _assess("C:/work/b", active=False, within_grace=True),
            "C:/work/c": _assess("C:/work/c", active=False),
        }

        assert occupied_count(assessments) == 2
