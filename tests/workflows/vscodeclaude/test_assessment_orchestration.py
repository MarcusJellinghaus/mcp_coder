"""Tests for the assessment orchestration (build / apply / audit / logging).

``build_assessments`` is the builder (snapshot once, no disk writes);
``apply_assessments`` is the single mutation point (last_active advance and
``inactive_since`` stamps in one atomic save, plus one audit run-block when the
caller acted or a stamp changed).
"""

from datetime import datetime
from unittest.mock import Mock, patch

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.workflows.vscodeclaude.assessment import (
    apply_assessments,
    build_assessments,
)
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    INACTIVE_CONFIRM_SECONDS,
    assess_session,
)
from mcp_coder.workflows.vscodeclaude.types import SessionAction, VSCodeClaudeSession
from tests.github_factories import make_issue_data
from tests.label_data import minimal_labels_config
from tests.workflows.vscodeclaude.conftest import (
    make_issue_facts,
    make_session_at,
    make_signals,
)

_SNAP = "mcp_coder.workflows.vscodeclaude.assessment.capture_detection_snapshot"
_GATHER = "mcp_coder.workflows.vscodeclaude.assessment.gather_signals"
_GIT_STATUS = "mcp_coder.workflows.vscodeclaude.assessment.get_folder_git_state"
_IGNORE = "mcp_coder.workflows.vscodeclaude.assessment.load_label_catalogue"
_NO_IGNORE = catalogue_from_config({**minimal_labels_config(), "ignore_labels": []})
_USERNAME = "mcp_coder.workflows.vscodeclaude.assessment.get_github_username"
_LOAD = "mcp_coder.workflows.vscodeclaude.assessment.load_sessions"
_SAVE = "mcp_coder.workflows.vscodeclaude.assessment.save_sessions"
_AUDIT_PATH = "mcp_coder.workflows.vscodeclaude.audit.get_audit_file_path"


class TestBuildAssessments:
    """Builder: snapshot once, no disk writes, one entry per session."""

    @patch(_SAVE)
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_build_assessments_performs_no_disk_writes(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
        mock_save: Mock,
    ) -> None:
        """build_assessments never writes sessions.json (save_sessions untouched)."""
        mock_gather.return_value = make_signals(title_match=True, found_pid=7)
        sessions = [make_session_at("C:/work/a", 1)]

        result = build_assessments(sessions, cached_issues_by_repo=None)

        assert set(result) == {"C:/work/a"}
        assert result["C:/work/a"].verdict.active is True
        mock_save.assert_not_called()

    @patch(_SAVE)
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_snapshot_captured_exactly_once_per_call(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: Mock,
        mock_gather: Mock,
        mock_git: object,
        mock_save: object,
    ) -> None:
        """One DetectionSnapshot per build (R4), gathered once per session."""
        mock_gather.return_value = make_signals()
        sessions = [
            make_session_at("C:/work/a", 1),
            make_session_at("C:/work/b", 2),
            make_session_at("C:/work/c", 3),
        ]

        result = build_assessments(sessions)

        assert mock_snap.call_count == 1
        assert mock_gather.call_count == len(sessions)
        assert set(result) == {"C:/work/a", "C:/work/b", "C:/work/c"}

    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_no_cache_makes_no_username_call(
        self,
        mock_ignore: object,
        mock_username: Mock,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
    ) -> None:
        """Without a cache (offline, after a rate limit) GET /user is skipped."""
        mock_gather.return_value = make_signals()

        build_assessments([make_session_at("C:/work/a", 1)], None)

        mock_username.assert_not_called()

    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_with_cache_username_fetched_once(
        self,
        mock_ignore: object,
        mock_username: Mock,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
    ) -> None:
        """With a cache the username is fetched once for all sessions."""
        mock_gather.return_value = make_signals()
        sessions = [make_session_at("C:/work/a", 1), make_session_at("C:/work/b", 2)]

        cache = {"owner/repo": {n: make_issue_data(number=n) for n in (1, 2)}}

        with patch(
            "mcp_coder.workflows.vscodeclaude.assessment._issue_facts",
            return_value=make_issue_facts(),
        ):
            build_assessments(sessions, cache)

        mock_username.assert_called_once()

    @patch(_GIT_STATUS, return_value=("Dirty", "unpushed"))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_dirty_reason_is_copied_into_the_assessment(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
    ) -> None:
        """The git state's reason lands on the assessment next to the status."""
        mock_gather.return_value = make_signals()

        result = build_assessments([make_session_at("C:/work/a", 1)], None)

        assert result["C:/work/a"].git_status == "Dirty"
        assert result["C:/work/a"].dirty_reason == "unpushed"

    @pytest.mark.parametrize(
        ("user_requested", "expected"),
        [(False, SessionAction.SKIP), (True, SessionAction.RESTART)],
    )
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_user_requested_skips_the_time_guard(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
        user_requested: bool,
        expected: SessionAction,
    ) -> None:
        """An unstamped inactive session restarts only when user-requested."""
        mock_gather.return_value = make_signals(folder_exists=True)

        issue = make_issue_data(
            number=1, labels=["status-07:code-review"], assignees=["testuser"]
        )

        result = build_assessments(
            [make_session_at("C:/work/a", 1)],
            {"owner/repo": {1: issue}},
            user_requested=user_requested,
        )

        assert result["C:/work/a"].decision.action == expected


class TestApplyAssessments:
    """Apply-only mutation point: last_active advance, single save."""

    @patch(_SAVE)
    @patch(_LOAD)
    def test_apply_never_changes_vscode_pid(
        self,
        mock_load: Mock,
        mock_save: Mock,
    ) -> None:
        """An active cmdline-found PID never overwrites the stored vscode_pid."""
        session = make_session_at("C:/work/a", 1)
        session["vscode_pid"] = 111
        session["vscode_pid_create_time"] = 1.0
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assessment = assess_session(
            folder="C:/work/a",
            signals=make_signals(title_match=True, found_pid=222),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )

        apply_assessments({"C:/work/a": assessment}, [session], write_audit=False)

        saved = mock_save.call_args[0][0]["sessions"][0]
        assert saved["vscode_pid"] == 111
        assert saved["vscode_pid_create_time"] == 1.0
        assert saved["last_active"] is True
        assert saved["last_active_rule"] == "title"
        mock_save.assert_called_once()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_apply_inactive_advances_last_active_false(
        self,
        mock_load: Mock,
        mock_save: Mock,
    ) -> None:
        """An inactive session advances last_active to False without touching PID."""
        session = make_session_at("C:/work/a", 1)
        session["vscode_pid"] = 100
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assessment = assess_session(
            folder="C:/work/a",
            signals=make_signals(folder_exists=True),  # all miss -> INACTIVE(NO_MATCH)
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=True,
        )

        apply_assessments({"C:/work/a": assessment}, [session], write_audit=False)

        saved = mock_save.call_args[0][0]["sessions"][0]
        assert saved["vscode_pid"] == 100  # unchanged
        assert saved["last_active"] is False
        assert saved["last_active_rule"] == "no_match"
        mock_save.assert_called_once()


_OLD_STAMP = "2026-01-01T00:00:00+00:00"


def _apply_one(
    mock_load: Mock,
    session: VSCodeClaudeSession,
    *,
    active: bool,
    within_grace: bool = False,
) -> VSCodeClaudeSession:
    """Apply one assessment to a store holding ``session`` (mutated in place)."""
    mock_load.return_value = {"sessions": [session], "last_updated": ""}
    assessment = assess_session(
        folder=session["folder"],
        signals=make_signals(
            folder_exists=True, title_match=active, within_grace=within_grace
        ),
        issue_facts=make_issue_facts(),
        git_status="Clean",
        directory_empty=False,
        prior_last_active=None,
    )
    apply_assessments({session["folder"]: assessment}, [session], write_audit=False)
    return session


class TestApplyAssessmentsInactiveSince:
    """apply_assessments writes and clears the ``inactive_since`` stamp."""

    @patch(_SAVE)
    @patch(_LOAD)
    def test_inactive_outside_grace_without_stamp_is_stamped(
        self, mock_load: Mock, mock_save: Mock
    ) -> None:
        saved = _apply_one(mock_load, make_session_at("C:/work/a", 1), active=False)

        stamp = datetime.fromisoformat(saved["inactive_since"])
        assert stamp.tzinfo is not None
        assert mock_save.call_args[0][0]["sessions"][0] is saved

    @patch(_SAVE)
    @patch(_LOAD)
    def test_inactive_with_stamp_keeps_stamp(
        self, mock_load: Mock, mock_save: Mock
    ) -> None:
        session = make_session_at("C:/work/a", 1)
        session["inactive_since"] = _OLD_STAMP

        saved = _apply_one(mock_load, session, active=False)

        assert saved["inactive_since"] == _OLD_STAMP

    @patch(_SAVE)
    @patch(_LOAD)
    def test_active_removes_stamp(self, mock_load: Mock, mock_save: Mock) -> None:
        session = make_session_at("C:/work/a", 1)
        session["inactive_since"] = _OLD_STAMP

        saved = _apply_one(mock_load, session, active=True)

        assert "inactive_since" not in saved

    @patch(_SAVE)
    @patch(_LOAD)
    def test_inactive_within_grace_is_not_stamped(
        self, mock_load: Mock, mock_save: Mock
    ) -> None:
        saved = _apply_one(
            mock_load, make_session_at("C:/work/a", 1), active=False, within_grace=True
        )

        assert "inactive_since" not in saved


class TestApplyAssessmentsAudit:
    """apply_assessments writes ONE run-block per invocation when write_audit=True."""

    @patch(_SAVE)
    @patch(_LOAD)
    def test_apply_records_destructive_delete_removed_by_cleanup(
        self,
        mock_load: Mock,
        mock_save: Mock,
        tmp_path: object,
        monkeypatch: object,
    ) -> None:
        """The audit captures a delete record even after cleanup removed it.

        Regression for the #985 audit-drop bug: cleanup/restart run BEFORE apply
        and persist their deletions, so by apply time ``load_sessions`` no longer
        returns the deleted session (here #38). The audit must still record it,
        because it is sourced from the build-time ``assessments`` + ``sessions``
        list, NOT from the post-cleanup store. The store here returns only the
        surviving session_a — realistically mirroring the cleanup-then-apply
        order — while the full build-time list is threaded through.
        """
        import json as _json
        from pathlib import Path as _Path

        audit_file = _Path(str(tmp_path)) / "vscodeclaude_audit.json"
        monkeypatch.setattr(_AUDIT_PATH, lambda: audit_file)  # type: ignore[attr-defined]

        session_a = make_session_at("C:/work/a", 1)
        session_b = make_session_at("C:/work/b", 38)
        # Post-cleanup store: session_b was DELETEd and saved out before apply.
        mock_load.return_value = {
            "sessions": [session_a],
            "last_updated": "",
        }

        active = assess_session(
            folder="C:/work/a",
            signals=make_signals(title_match=True),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )
        # #38-shaped: inactive long enough + stale + clean -> destructive DELETE.
        deleting = assess_session(
            folder="C:/work/b",
            signals=make_signals(
                folder_exists=True, inactive_seconds=INACTIVE_CONFIRM_SECONDS
            ),
            issue_facts=make_issue_facts(
                is_stale=True, stale_target="status-05:bot-pickup"
            ),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=False,
        )

        # Full build-time set (both sessions) threaded through, even though the
        # store only still holds the survivor.
        apply_assessments(
            {"C:/work/a": active, "C:/work/b": deleting},
            [session_a, session_b],
            write_audit=True,
        )

        data = _json.loads(audit_file.read_text(encoding="utf-8"))
        assert len(data["runs"]) == 1
        records = data["runs"][0]["records"]
        # One record per assessed session, INCLUDING the cleanup-deleted #38.
        assert len(records) == 2
        # The #38-shaped record is greppable as a one-glance post-mortem and
        # survives into the trail despite the session being gone from the store.
        deletes = [r for r in records if r["decision"]["action"] == "delete"]
        assert len(deletes) == 1
        assert deletes[0]["verdict"]["rule"] == "no_match"
        assert deletes[0]["decision"]["destructive"] is True
        assert deletes[0]["issue_number"] == 38
        # The survivor (still in the store) advances its last_active as before.
        assert mock_save.call_args[0][0]["sessions"][0]["last_active"] is True

    @patch(_SAVE)
    @patch(_LOAD)
    def test_status_path_writes_no_audit_record(
        self,
        mock_load: Mock,
        mock_save: Mock,
        tmp_path: object,
        monkeypatch: object,
    ) -> None:
        """write_audit=False (the status path never calls apply) leaves no file."""
        from pathlib import Path as _Path

        audit_file = _Path(str(tmp_path)) / "vscodeclaude_audit.json"
        monkeypatch.setattr(_AUDIT_PATH, lambda: audit_file)  # type: ignore[attr-defined]

        session = make_session_at("C:/work/a", 1)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        assessment = assess_session(
            folder="C:/work/a",
            signals=make_signals(title_match=True),
            issue_facts=make_issue_facts(),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=None,
        )

        apply_assessments({"C:/work/a": assessment}, [session], write_audit=False)

        assert not audit_file.exists()

    @patch(_SAVE)
    @patch(_LOAD)
    def test_locked_folder_retry_recurs_across_runs(
        self,
        mock_load: Mock,
        mock_save: Mock,
        tmp_path: object,
        monkeypatch: object,
    ) -> None:
        """A still-stale session recurs as a delete record across consecutive runs."""
        import json as _json
        from pathlib import Path as _Path

        audit_file = _Path(str(tmp_path)) / "vscodeclaude_audit.json"
        monkeypatch.setattr(_AUDIT_PATH, lambda: audit_file)  # type: ignore[attr-defined]

        session = make_session_at("C:/work/b", 38)
        mock_load.return_value = {"sessions": [session], "last_updated": ""}

        deleting = assess_session(
            folder="C:/work/b",
            signals=make_signals(
                folder_exists=True, inactive_seconds=INACTIVE_CONFIRM_SECONDS
            ),
            issue_facts=make_issue_facts(
                is_stale=True, stale_target="status-05:bot-pickup"
            ),
            git_status="Clean",
            directory_empty=False,
            prior_last_active=False,
        )

        apply_assessments({"C:/work/b": deleting}, [session], write_audit=True)
        # Stamped by the first call: the second changes no stamp, so it is
        # audited only because the caller acted.
        apply_assessments({"C:/work/b": deleting}, [session], write_audit=True)
        apply_assessments({"C:/work/b": deleting}, [session], write_audit=False)

        data = _json.loads(audit_file.read_text(encoding="utf-8"))
        assert len(data["runs"]) == 2
        for run in data["runs"]:
            assert run["records"][0]["decision"]["action"] == "delete"
            assert run["records"][0]["issue_number"] == 38


class TestBuildAssessmentsLogging:
    """Decision + transition logging emitted by build_assessments."""

    @patch(_SAVE)
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_transition_log_on_true_flip(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
        mock_save: object,
        caplog: object,
    ) -> None:
        """A prior-active session now inactive logs the active->inactive flip."""
        import logging as _logging

        mock_gather.return_value = make_signals(folder_exists=True)  # miss -> inactive
        session = make_session_at("C:/work/a", 1)
        session["last_active"] = True
        session["last_active_rule"] = "title"

        with caplog.at_level(_logging.INFO):  # type: ignore[attr-defined]
            build_assessments([session])

        assert "flipped active->inactive" in caplog.text  # type: ignore[attr-defined]
        assert "was rule=title" in caplog.text  # type: ignore[attr-defined]

    @patch(_SAVE)
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_no_transition_log_on_none_prior(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
        mock_save: object,
        caplog: object,
    ) -> None:
        """A None prior baseline is a blind spot, never logged as a flip."""
        import logging as _logging

        mock_gather.return_value = make_signals(folder_exists=True)  # miss -> inactive
        session = make_session_at("C:/work/a", 1)
        session["last_active"] = None

        with caplog.at_level(_logging.INFO):  # type: ignore[attr-defined]
            build_assessments([session])

        assert "flipped active->inactive" not in caplog.text  # type: ignore[attr-defined]

    @patch(_SAVE)
    @patch(_GIT_STATUS, return_value=("Clean", None))
    @patch(_GATHER)
    @patch(_SNAP)
    @patch(_USERNAME, return_value="testuser")
    @patch(_IGNORE, return_value=_NO_IGNORE)
    def test_decision_line_logged(
        self,
        mock_ignore: object,
        mock_username: object,
        mock_snap: object,
        mock_gather: Mock,
        mock_git: object,
        mock_save: object,
        caplog: object,
    ) -> None:
        """Each assessed session logs a one-glance verdict/action decision line."""
        import logging as _logging

        mock_gather.return_value = make_signals(title_match=True)
        session = make_session_at("C:/work/a", 1)

        with caplog.at_level(_logging.INFO):  # type: ignore[attr-defined]
            build_assessments([session])

        assert "assess #1" in caplog.text  # type: ignore[attr-defined]
        assert "rule=title" in caplog.text  # type: ignore[attr-defined]
        assert "action=keep_active" in caplog.text  # type: ignore[attr-defined]
