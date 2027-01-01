"""Tests for ``render_explain``, the on-demand dump of session assessments.

``render_explain`` renders the already-built assessments via the shared
``SessionAssessment.to_explain()`` serializer.
"""

from mcp_coder.workflows.vscodeclaude.assessment import render_explain
from tests.workflows.vscodeclaude.conftest import make_sample_assessment


class TestRenderExplain:
    """render_explain dumps the full signals + winning rule per session."""

    def test_includes_every_signal_field_and_winning_rule(self) -> None:
        """Every DetectionSignals field and the winning rule appear in the dump."""
        text = render_explain({"/path/to/folder": make_sample_assessment()})

        for signal_field in (
            "folder_exists",
            "title_match",
            "cmdline_match",
            "pid_alive",
            "found_pid",
            "age_seconds",
            "within_grace",
            "directory_empty",
            "window_count",
            "title_authoritative",
        ):
            assert signal_field in text

        # Winning liveness rule + the decided action are both rendered.
        assert "title" in text
        assert "keep_active" in text
        assert "/path/to/folder" in text

    def test_transition_block_includes_prior_last_active(self) -> None:
        """The transition section lists the prior ``last_active`` baseline."""
        text = render_explain({"/path/to/folder": make_sample_assessment()})

        assert "transition:\n  flipped_to_inactive: False\n" in text
        assert "  prior_last_active: False" in text

    def test_one_block_per_session(self) -> None:
        """Each session contributes its own to_explain() block."""
        assessments = {
            "/a": make_sample_assessment("/a"),
            "/b": make_sample_assessment("/b"),
        }

        text = render_explain(assessments)

        assert "folder: /a" in text
        assert "folder: /b" in text

    def test_empty_assessments_render_empty_string(self) -> None:
        """No sessions -> empty string (no crash)."""
        assert render_explain({}) == ""
