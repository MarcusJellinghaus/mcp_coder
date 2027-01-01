"""Test type definitions and constants for VSCode Claude session management."""

import dataclasses

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.workflows.vscodeclaude.types import (
    DEFAULT_MAX_SESSIONS,
    Decision,
    IssueState,
    LaunchOutcome,
    LivenessRule,
    LivenessVerdict,
    RepoVSCodeClaudeConfig,
    SessionAction,
    Transition,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    VSCodeClaudeSessionStore,
    record_outcome,
)
from tests.workflows.vscodeclaude.conftest import make_sample_assessment, make_signals


class TestTypes:
    """Test type definitions and constants."""

    def test_default_max_sessions(self) -> None:
        """Default max sessions is 3."""
        assert DEFAULT_MAX_SESSIONS == 3


class TestTypeHints:
    """Test TypedDict structure validation."""

    def test_vscodeclaude_session_type_structure(self) -> None:
        """VSCodeClaudeSession has all required fields."""
        annotations = VSCodeClaudeSession.__annotations__
        expected_fields = {
            "folder",
            "repo",
            "issue_number",
            "status",
            "vscode_pid",
            "vscode_pid_create_time",
            "started_at",
            "restarted_at",
            "is_intervention",
            "last_active",
            "last_active_rule",
            "inactive_since",
        }
        assert set(annotations.keys()) == expected_fields
        assert VSCodeClaudeSession.__optional_keys__ == frozenset(
            {"restarted_at", "inactive_since"}
        )

    def test_vscodeclaude_session_store_type_structure(self) -> None:
        """VSCodeClaudeSessionStore has all required fields."""
        annotations = VSCodeClaudeSessionStore.__annotations__
        expected_fields = {"sessions", "last_updated"}
        assert set(annotations.keys()) == expected_fields

    def test_vscodeclaude_config_type_structure(self) -> None:
        """VSCodeClaudeConfig has all required fields."""
        annotations = VSCodeClaudeConfig.__annotations__
        expected_fields = {"workspace_base", "max_sessions"}
        assert set(annotations.keys()) == expected_fields

    def test_repo_vscodeclaude_config_type_structure(self) -> None:
        """RepoVSCodeClaudeConfig has all expected fields."""
        annotations = RepoVSCodeClaudeConfig.__annotations__
        expected_fields = {
            "setup_commands_windows",
            "setup_commands_linux",
            "setup_commands_macos",
        }
        assert set(annotations.keys()) == expected_fields

    def test_vscodeclaude_session_creation(self) -> None:
        """Can create a valid VSCodeClaudeSession instance."""
        session: VSCodeClaudeSession = {
            "folder": "/path/to/folder",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-01:created",
            "vscode_pid": 1234,
            "vscode_pid_create_time": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
            "last_active": None,
            "last_active_rule": None,
        }
        assert isinstance(session["folder"], str)
        assert isinstance(session["repo"], str)
        assert isinstance(session["issue_number"], int)
        assert isinstance(session["status"], str)
        assert session["vscode_pid"] is None or isinstance(session["vscode_pid"], int)
        assert isinstance(session["started_at"], str)
        assert isinstance(session["is_intervention"], bool)

    def test_vscodeclaude_session_store_creation(self) -> None:
        """Can create a valid VSCodeClaudeSessionStore instance."""
        store: VSCodeClaudeSessionStore = {
            "sessions": [],
            "last_updated": "2024-01-01T00:00:00Z",
        }
        assert isinstance(store["sessions"], list)
        assert isinstance(store["last_updated"], str)

    def test_vscodeclaude_config_creation(self) -> None:
        """Can create a valid VSCodeClaudeConfig instance."""
        config: VSCodeClaudeConfig = {
            "workspace_base": "/path/to/workspace",
            "max_sessions": 5,
        }
        assert isinstance(config["workspace_base"], str)
        assert isinstance(config["max_sessions"], int)

    def test_repo_vscodeclaude_config_creation(self) -> None:
        """Can create a valid RepoVSCodeClaudeConfig instance."""
        config: RepoVSCodeClaudeConfig = {
            "setup_commands_windows": ["cmd1", "cmd2"],
            "setup_commands_linux": ["cmd3", "cmd4"],
            "setup_commands_macos": ["cmd5", "cmd6"],
        }
        assert isinstance(config["setup_commands_windows"], list)
        assert isinstance(config["setup_commands_linux"], list)
        assert isinstance(config["setup_commands_macos"], list)

    def test_repo_vscodeclaude_config_partial(self) -> None:
        """Can create a partial RepoVSCodeClaudeConfig instance."""
        config: RepoVSCodeClaudeConfig = {"setup_commands_windows": ["cmd1"]}
        assert "setup_commands_windows" in config
        assert "setup_commands_linux" not in config
        assert "setup_commands_macos" not in config

    def test_repo_vscodeclaude_config_macos_only(self) -> None:
        """Can create RepoVSCodeClaudeConfig with only setup_commands_macos."""
        config: RepoVSCodeClaudeConfig = {"setup_commands_macos": ["brew install foo"]}
        assert config["setup_commands_macos"] == ["brew install foo"]
        assert "setup_commands_windows" not in config
        assert "setup_commands_linux" not in config


class TestAssessmentEnums:
    """Enums carry stable string values."""

    def test_liveness_rule_values(self) -> None:
        assert LivenessRule.TITLE.value == "title"
        assert LivenessRule.PID.value == "pid"
        assert LivenessRule.CMDLINE.value == "cmdline"
        assert LivenessRule.NO_ARTIFACTS.value == "no_artifacts"
        assert LivenessRule.NO_MATCH.value == "no_match"
        assert LivenessRule.SETUP.value == "setup_process"

    def test_session_action_values(self) -> None:
        assert SessionAction.KEEP_ACTIVE.value == "keep_active"
        assert SessionAction.RESTART.value == "restart"
        assert SessionAction.DELETE.value == "delete"
        assert SessionAction.REMOVE_MISSING.value == "remove_missing"
        assert SessionAction.INVESTIGATE_ZOMBIE.value == "investigate_zombie"
        assert SessionAction.SKIP.value == "skip"


class TestAssessmentFrozen:
    """Every assessment dataclass is frozen (apply() cannot mutate it)."""

    def test_detection_signals_frozen(self) -> None:
        signals = make_signals(title_match=True)
        with pytest.raises(dataclasses.FrozenInstanceError):
            signals.title_match = False  # type: ignore[misc]

    def test_liveness_verdict_frozen(self) -> None:
        verdict = LivenessVerdict(active=True, rule=LivenessRule.TITLE)
        with pytest.raises(dataclasses.FrozenInstanceError):
            verdict.active = False  # type: ignore[misc]

    def test_issue_state_frozen(self) -> None:
        state = IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            state.is_open = False  # type: ignore[misc]

    def test_transition_frozen(self) -> None:
        transition = Transition(flipped_to_inactive=False, prior_last_active=False)
        with pytest.raises(dataclasses.FrozenInstanceError):
            transition.flipped_to_inactive = True  # type: ignore[misc]

    def test_decision_frozen(self) -> None:
        decision = Decision(action=SessionAction.SKIP, reason="x", destructive=False)
        with pytest.raises(dataclasses.FrozenInstanceError):
            decision.destructive = True  # type: ignore[misc]

    def test_session_assessment_frozen(self) -> None:
        assessment = make_sample_assessment()
        with pytest.raises(dataclasses.FrozenInstanceError):
            assessment.folder = "other"  # type: ignore[misc]


class TestSessionAssessmentEmbedding:
    """SessionAssessment embeds the four typed sub-results, not flattened fields."""

    def test_embeds_sub_results(self) -> None:
        assessment = make_sample_assessment()
        assert assessment.verdict.active is True
        assert assessment.verdict.rule is LivenessRule.TITLE
        assert assessment.decision.action is SessionAction.KEEP_ACTIVE
        assert assessment.transition.flipped_to_inactive is False
        assert assessment.issue_state.is_eligible is True

    def test_issue_state_stale_target_defaults_none(self) -> None:
        state = IssueState(
            is_open=True,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        )
        assert state.stale_target is None


class TestSessionAssessmentSerializer:
    """The single serializer flattens signals + four sub-results."""

    def test_to_audit_record_includes_session_metadata(self) -> None:
        assessment = make_sample_assessment()
        session: VSCodeClaudeSession = {
            "folder": "/path/to/folder",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": 1234,
            "vscode_pid_create_time": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
            "last_active": None,
            "last_active_rule": None,
        }
        record = assessment.to_audit_record(session)
        assert record["repo"] == "owner/repo"
        assert record["issue_number"] == 123
        assert record["status"] == "status-07:code-review"
        assert record["verdict"]["rule"] == "title"
        assert record["decision"]["action"] == "keep_active"
        assert record["signals"]["title_match"] is True

    def test_to_explain_returns_string(self) -> None:
        assessment = make_sample_assessment()
        text = assessment.to_explain()
        assert isinstance(text, str)
        assert "folder: /path/to/folder" in text
        assert "verdict:" in text

    def test_to_explain_includes_signals_rule_and_action(self) -> None:
        text = make_sample_assessment().to_explain()

        for signal_field in dataclasses.fields(make_signals()):
            assert f"  {signal_field.name}: " in text
        assert "  rule: title\n" in text
        assert "  action: keep_active\n" in text

    def test_to_explain_transition_block(self) -> None:
        text = make_sample_assessment().to_explain()

        assert (
            "transition:\n  flipped_to_inactive: False\n  prior_last_active: False\n"
        ) in text


class TestLabelsJsonVscodeclaudeMetadata:
    """Test that labels.json has required vscodeclaude metadata."""

    def test_human_action_labels_have_vscodeclaude_metadata(self) -> None:
        """All human_action labels have required vscodeclaude fields."""
        human_action_labels = [
            info
            for info in load_label_catalogue().statuses.values()
            if info.category == "human_action"
        ]

        assert len(human_action_labels) == 39

        for info in human_action_labels:
            block = info.vscodeclaude
            assert block is not None, f"Missing vscodeclaude in {info.name}"
            assert block.emoji, f"Missing emoji in {info.name}"
            assert block.display_name, f"Missing display_name in {info.name}"
            assert block.stage_short, f"Missing stage_short in {info.name}"
            assert all(isinstance(cmd, str) for cmd in block.commands), (
                f"All commands must be strings in {info.name}"
            )

    def test_pr_created_has_no_commands(self) -> None:
        """status-10:pr-created has a vscodeclaude block without commands."""
        pr_created = load_label_catalogue().statuses["status-10:pr-created"]

        assert pr_created.vscodeclaude is not None
        assert pr_created.vscodeclaude.commands == ()


class TestRecordOutcome:
    """record_outcome appends a stamped LaunchOutcome or does nothing."""

    def test_none_sink_is_noop(self) -> None:
        record_outcome(None, "owner/repo", 1, "started", "status-01:created")

    def test_appends_one_stamped_outcome(self) -> None:
        outcomes: list[LaunchOutcome] = []

        record_outcome(outcomes, "owner/repo", None, "skipped", "at capacity (3/3)")

        assert len(outcomes) == 1
        outcome = outcomes[0]
        assert (outcome.repo, outcome.issue, outcome.kind, outcome.reason) == (
            "owner/repo",
            None,
            "skipped",
            "at capacity (3/3)",
        )
        assert outcome.at.tzinfo is not None
