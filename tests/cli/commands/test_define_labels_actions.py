"""Tests for GitHub Action workflow generation in define_labels_actions.

Tests cover:
- build_promotions() function
- generate_label_new_issues_yml() function
- generate_approve_command_yml() function
- generate_analyse_command_yml() function
- write_github_actions() function
"""

import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from mcp_coder.cli.commands.define_labels_actions import (
    build_promotions,
    generate_analyse_command_yml,
    generate_approve_command_yml,
    generate_label_new_issues_yml,
    write_github_actions,
)
from mcp_coder.config.label_config import (
    build_label_lookups,
    get_ignore_status_label_names,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.workflows.analyse_issue.definition import (
    COMMAND_SOURCE_LABEL_IDS,
    COMMAND_TARGET_LABEL_IDS,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
_WORKFLOW_NAMES = ["label-new-issues.yml", "approve-command.yml"]
_DOC_FILES = ["docs/repository-setup/github.md", "docs/getting-started/label-setup.md"]

_USES_RE = re.compile(r"^\s*(?:- )?uses:")
_PIN_RE = re.compile(r"^\s*(?:- )?uses: [\w.\-/]+@[0-9a-f]{40} # v\d")
_PROMOTIONS_PREFIX = "const promotions = "

_BLOCKED_PROMOTIONS: list[tuple[str, str, str | None]] = [
    (
        "status-01:created",
        "status-02:awaiting-planning",
        "status-01b:analysed-awaiting-blocker",
    ),
    (
        "status-01b:analysed-awaiting-blocker",
        "status-02:awaiting-planning",
        "status-01b:analysed-awaiting-blocker",
    ),
    ("status-04:plan-review", "status-05:plan-ready", None),
]


def _script(content: str) -> str:
    """Return the github-script source of the approve workflow."""
    parsed = yaml.safe_load(content)
    script: str = parsed["jobs"]["handle-approve"]["steps"][0]["with"]["script"]
    return script


def _promotions_object(content: str) -> dict[str, Any]:
    """Return the JSON promotions object embedded in the approve script."""
    line = next(
        line
        for line in _script(content).splitlines()
        if line.startswith(_PROMOTIONS_PREFIX)
    )
    result: dict[str, Any] = json.loads(
        line.removeprefix(_PROMOTIONS_PREFIX).removesuffix(";")
    )
    return result


_ANALYSE_SOURCES = ["status-01:created", "status-11q:issue-your-turn"]
_ANALYSE_TARGETS = {"/analyse": "status-11:issue-analysis-bot"}


def _analyse_script(content: str) -> str:
    """Return the github-script source of the analyse workflow."""
    parsed = yaml.safe_load(content)
    script: str = parsed["jobs"]["handle-analyse"]["steps"][0]["with"]["script"]
    return script


def _generated_workflows() -> dict[str, str]:
    """Return generated workflow YAML text keyed by file name."""
    return {
        "label-new-issues.yml": generate_label_new_issues_yml("status-01:created"),
        "approve-command.yml": generate_approve_command_yml(
            [("status-01:created", "status-02:awaiting-planning", None)]
        ),
        "analyse-command.yml": generate_analyse_command_yml(
            _ANALYSE_SOURCES, _ANALYSE_TARGETS
        ),
    }


def _bundled_analyse_yml() -> str:
    """Return the analyse workflow generated from the bundled labels config."""
    config = load_labels_config(get_labels_config_path())
    id_to_name = build_label_lookups(config)["id_to_name"]
    return generate_analyse_command_yml(
        [id_to_name[i] for i in COMMAND_SOURCE_LABEL_IDS],
        {cmd: id_to_name[i] for cmd, i in COMMAND_TARGET_LABEL_IDS.items()},
        get_ignore_status_label_names(config),
    )


class TestBuildPromotions:
    """Test build_promotions() function."""

    def test_builds_from_promotes_to_fields(self) -> None:
        """Extracts (current, target, None) tuples from promotes_to fields."""
        config: dict[str, Any] = {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "promotes_to": "status-02:awaiting-planning",
                },
                {"name": "status-02:awaiting-planning"},
                {"name": "status-03:planning"},
                {
                    "name": "status-04:plan-review",
                    "promotes_to": "status-05:plan-ready",
                },
                {"name": "status-05:plan-ready"},
                {"name": "status-06:implementing"},
                {"name": "status-07:code-review", "promotes_to": "status-08:ready-pr"},
                {"name": "status-08:ready-pr"},
            ]
        }
        result = build_promotions(config)
        assert result == [
            ("status-01:created", "status-02:awaiting-planning", None),
            ("status-04:plan-review", "status-05:plan-ready", None),
            ("status-07:code-review", "status-08:ready-pr", None),
        ]

    def test_target_listed_before_source(self) -> None:
        """The target is read from the field, not from list order."""
        config: dict[str, Any] = {
            "workflow_labels": [
                {"name": "status-02:awaiting-planning"},
                {
                    "name": "status-01:created",
                    "promotes_to": "status-02:awaiting-planning",
                },
            ]
        }
        result = build_promotions(config)
        assert result == [("status-01:created", "status-02:awaiting-planning", None)]

    def test_carries_blocked_target(self) -> None:
        """promotes_to_when_blocked is the third tuple element."""
        config: dict[str, Any] = {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "promotes_to": "status-02:awaiting-planning",
                    "promotes_to_when_blocked": "status-01b:analysed-awaiting-blocker",
                },
                {"name": "status-01b:analysed-awaiting-blocker"},
                {"name": "status-02:awaiting-planning"},
            ]
        }
        result = build_promotions(config)
        assert result == [
            (
                "status-01:created",
                "status-02:awaiting-planning",
                "status-01b:analysed-awaiting-blocker",
            )
        ]

    def test_empty_when_no_promotes_to(self) -> None:
        """Returns empty list when no label has promotes_to."""
        config: dict[str, Any] = {
            "workflow_labels": [
                {"name": "status-01:created"},
                {"name": "status-02:awaiting-planning"},
            ]
        }
        result = build_promotions(config)
        assert result == []


class TestGenerateLabelNewIssuesYml:
    """Test generate_label_new_issues_yml() function."""

    def test_contains_default_label(self) -> None:
        """Generated YAML references the default label name."""
        content = generate_label_new_issues_yml("status-01:created")
        assert "status-01:created" in content

    def test_valid_yaml_structure(self) -> None:
        """Generated content is valid YAML with expected structure."""
        content = generate_label_new_issues_yml("status-01:created")
        parsed = yaml.safe_load(content)
        assert parsed["name"] == "Label New Issues"
        # YAML parses 'on' as boolean True
        assert "issues" in parsed[True]
        assert "add-label" in parsed["jobs"]

    def test_uses_github_script_action(self) -> None:
        """Generated YAML uses actions/github-script."""
        content = generate_label_new_issues_yml("status-01:created")
        assert "actions/github-script@" in content

    def test_different_default_label(self) -> None:
        """Works with a non-standard default label name."""
        content = generate_label_new_issues_yml("my-custom-label")
        assert "my-custom-label" in content
        assert "status-01:created" not in content


class TestGenerateApproveCommandYml:
    """Test generate_approve_command_yml() function."""

    def test_contains_promotion_paths(self) -> None:
        """Generated YAML includes all promotion source/target pairs."""
        promotions: list[tuple[str, str, str | None]] = [
            ("status-01:created", "status-02:awaiting-planning", None),
            ("status-04:plan-review", "status-05:plan-ready", None),
        ]
        content = generate_approve_command_yml(promotions)
        assert "status-01:created" in content
        assert "status-02:awaiting-planning" in content
        assert "status-04:plan-review" in content
        assert "status-05:plan-ready" in content

    def test_valid_yaml_structure(self) -> None:
        """Generated content is valid YAML with expected structure."""
        promotions: list[tuple[str, str, str | None]] = [
            ("status-01:created", "status-02:awaiting-planning", None),
        ]
        content = generate_approve_command_yml(promotions)
        parsed = yaml.safe_load(content)
        assert parsed["name"] == "Approve Command"
        # YAML parses 'on' as boolean True
        assert "issue_comment" in parsed[True]
        assert "handle-approve" in parsed["jobs"]

    def test_multiple_promotions_valid_yaml(self) -> None:
        """Every current status appears in the promotions object."""
        promotions: list[tuple[str, str, str | None]] = [
            ("status-01:created", "status-02:awaiting-planning", None),
            ("status-04:plan-review", "status-05:plan-ready", None),
            ("status-07:code-review", "status-08:ready-pr", None),
        ]
        content = generate_approve_command_yml(promotions)
        parsed = yaml.safe_load(content)
        assert parsed["name"] == "Approve Command"
        assert set(_promotions_object(content)) == {c for c, _, _ in promotions}

    def test_empty_promotions(self) -> None:
        """Works with empty promotions list."""
        content = generate_approve_command_yml([])
        parsed = yaml.safe_load(content)
        assert parsed is not None
        assert not _promotions_object(content)

    def test_promotions_object(self) -> None:
        """The promotions object maps each current status to its targets."""
        content = generate_approve_command_yml(_BLOCKED_PROMOTIONS)
        assert _promotions_object(content) == {
            c: {"to": t, "whenBlocked": b} for c, t, b in _BLOCKED_PROMOTIONS
        }

    @pytest.mark.parametrize(
        "fragment",
        [
            "issue_dependencies_summary",
            "dependencies/blocked_by",
            "per_page: 100",
            "state === 'open'",
            "re-analysis once it is merged",
            "is still",
            "the token cannot read",
            "blocker check failed: ${listError}",
            "Status promoted to",
            "core.warning(",
            "Cannot promote issue",
        ],
    )
    def test_script_contains(self, fragment: str) -> None:
        """The script carries the blocker check and every comment text."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert fragment in script

    def test_cross_repo_blockers_named_with_repo(self) -> None:
        """Blockers in this repo show as #N, others as owner/repo#N."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert "const here = `${owner}/${repo}`.toLowerCase();" in script
        assert "const fullName = ref.repository_url.split('/repos/')[1];" in script
        assert (
            "return fullName.toLowerCase() === here"
            " ? `#${ref.number}` : `${fullName}#${ref.number}`;"
        ) in script

    def test_failed_blocker_count_falls_back_to_promotes_to(self) -> None:
        """A failed issue read leaves the open count at 0, so the target is to."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        count_read = script.index("data.issue_dependencies_summary?.blocked_by ?? 0")
        warning = script.index(
            "core.warning(`Blocker check failed, promoting to ${to}: "
            "${error.message}`);"
        )
        default_target = script.index("let target = to;")
        blocked_target = script.index(
            "if (openBlockers > 0) {\n  target = whenBlocked;"
        )
        assert "let openBlockers = 0;" in script
        assert count_read < warning < default_target < blocked_target

    def test_script_has_no_expression_syntax(self) -> None:
        """The script contains no GitHub expression syntax."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert "${{" not in script

    def test_failed_blocker_list_is_not_reported_as_unreadable(self) -> None:
        """A failed blocked_by request is not swallowed as an empty list."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert "({ data: [] })" not in script
        assert "listError = error.message" in script

    def test_permissions(self) -> None:
        """Workflow grants nothing; the job may write issues only."""
        parsed = yaml.safe_load(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert parsed["permissions"] == {}
        assert parsed["jobs"]["handle-approve"]["permissions"] == {"issues": "write"}

    def test_job_gated_on_author_association(self) -> None:
        """Job runs only for OWNER/MEMBER/COLLABORATOR commenters."""
        content = generate_approve_command_yml(
            [("status-01:created", "status-02:awaiting-planning", None)]
        )
        parsed = yaml.safe_load(content)
        cond = parsed["jobs"]["handle-approve"]["if"]
        assert "github.event.comment.author_association" in cond
        assert 'fromJSON(\'["OWNER","MEMBER","COLLABORATOR"]\')' in cond

    def test_ignore_status_names_embedded_lower_cased(self) -> None:
        """ignore_status label names are embedded lower-cased, in order."""
        script = _script(
            generate_approve_command_yml(_BLOCKED_PROMOTIONS, ["Overview", "Epic"])
        )
        assert 'const ignoreStatus = ["overview", "epic"];' in script

    def test_ignore_status_default_is_empty(self) -> None:
        """Without ignore_status names the list is empty."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS))
        assert "const ignoreStatus = [];" in script

    def test_ignore_status_guard(self) -> None:
        """The guard compares ignoring case and names the replacing label."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS, ["Epic"]))
        assert "ignoreStatus.includes(l.toLowerCase())" in script
        assert "⚠️ Not promoted: label ${replaced} replaces the status" in script

    def test_ignore_status_guard_before_promotion_lookup(self) -> None:
        """An ignore_status issue is refused before its status is looked up."""
        script = _script(generate_approve_command_yml(_BLOCKED_PROMOTIONS, ["Epic"]))
        assert script.index("const ignoreStatus =") < script.index("const current =")
        assert script.index("replaces the status") < script.index("const current =")

    def test_generic_success_comment(self) -> None:
        """Success comment names the target without a bot hint."""
        content = generate_approve_command_yml(
            [("status-01:created", "status-02:awaiting-planning", None)]
        )
        assert "Status promoted to" in content
        assert "The bot can now pick up" not in content


class TestGenerateAnalyseCommandYml:
    """Test generate_analyse_command_yml() function."""

    def test_valid_yaml_structure(self) -> None:
        """Valid YAML with name, trigger and permissions."""
        parsed = yaml.safe_load(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert parsed["name"] == "Analyse Command"
        # YAML parses 'on' as boolean True
        assert "issue_comment" in parsed[True]
        assert parsed["permissions"] == {}
        assert parsed["jobs"]["handle-analyse"]["permissions"] == {"issues": "write"}

    def test_job_gated_on_command_and_author_association(self) -> None:
        """Job runs only for /analyse comments by OWNER/MEMBER/COLLABORATOR."""
        parsed = yaml.safe_load(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        cond = parsed["jobs"]["handle-analyse"]["if"]
        assert "contains(github.event.comment.body, '/analyse')" in cond
        assert "github.event.issue.pull_request == null" in cond
        assert "github.event.comment.author_association" in cond
        assert 'fromJSON(\'["OWNER","MEMBER","COLLABORATOR"]\')' in cond

    def test_exact_match(self) -> None:
        """The script acts only on a comment that is exactly a table key."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert "const command = context.payload.comment.body.trim();" in script
        assert "if (!Object.hasOwn(targets, command)) {\n  return;\n}" in script

    def test_reads_issue_before_status_lookup(self) -> None:
        """Labels come from a fresh issue read, not the event copy."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert script.index("github.rest.issues.get(") < script.index("const current =")
        assert "context.payload.issue.labels" not in script

    def test_sources_target_and_ignore_list_embedded(self) -> None:
        """Sources, target and the lower-cased ignore list are embedded as JSON."""
        script = _analyse_script(
            generate_analyse_command_yml(
                _ANALYSE_SOURCES, _ANALYSE_TARGETS, ["Overview", "Epic"]
            )
        )
        assert f"const sources = {json.dumps(_ANALYSE_SOURCES)};" in script
        assert f"const targets = {json.dumps(_ANALYSE_TARGETS)};" in script
        assert 'const ignoreStatus = ["overview", "epic"];' in script

    def test_ignore_status_default_is_empty(self) -> None:
        """Without ignore_status names the list is empty."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert "const ignoreStatus = [];" in script

    @pytest.mark.parametrize(
        "fragment",
        [
            "⚠️ Not started: label ${replaced} replaces the status",
            "⚠️ Cannot start the analysis. The issue must have one of these statuses:",
            "Current labels: ${statuses}",
            "✅ Status set to \\`${target}\\` (from \\`${current}\\`):"
            " the bot starts the analysis.",
            "labels: [target]",
        ],
    )
    def test_script_contains(self, fragment: str) -> None:
        """The script carries the refusal and success texts."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert fragment in script

    def test_ignore_status_guard_before_status_lookup(self) -> None:
        """An ignore_status issue is refused before its status is looked up."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS, ["Epic"])
        )
        assert script.index("replaces the status") < script.index("const current =")

    def test_script_has_no_expression_syntax(self) -> None:
        """The script contains no GitHub expression syntax."""
        script = _analyse_script(
            generate_analyse_command_yml(_ANALYSE_SOURCES, _ANALYSE_TARGETS)
        )
        assert "${{" not in script


class TestGeneratedWorkflowHardening:
    """Test hardening shared by all generated workflows."""

    @pytest.mark.parametrize(
        "name", ["label-new-issues.yml", "approve-command.yml", "analyse-command.yml"]
    )
    def test_top_level_permissions_empty(self, name: str) -> None:
        """Top-level permissions grant nothing by default."""
        parsed = yaml.safe_load(_generated_workflows()[name])
        assert parsed["permissions"] == {}

    @pytest.mark.parametrize(
        "name", ["label-new-issues.yml", "approve-command.yml", "analyse-command.yml"]
    )
    def test_uses_sha_pinned(self, name: str) -> None:
        """Every uses: line is pinned to a 40-hex SHA with a version comment."""
        content = _generated_workflows()[name]
        uses_lines = [line for line in content.splitlines() if _USES_RE.match(line)]
        assert uses_lines
        for line in uses_lines:
            assert _PIN_RE.match(line), line


class TestWriteGithubActions:
    """Test write_github_actions() function."""

    def _make_config(self) -> dict[str, Any]:
        """Build a minimal config with a default label that has promotes_to."""
        return {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "default": True,
                    "promotes_to": "status-02:awaiting-planning",
                },
                {"name": "status-02:awaiting-planning"},
            ]
        }

    def test_writes_two_files(self, tmp_path: Path) -> None:
        """Writes label-new-issues.yml and approve-command.yml."""
        config = self._make_config()
        result = write_github_actions(tmp_path, config)

        assert len(result) == 2
        workflows_dir = tmp_path / ".github" / "workflows"
        assert (workflows_dir / "label-new-issues.yml").exists()
        assert (workflows_dir / "approve-command.yml").exists()

    def test_dry_run_does_not_write(self, tmp_path: Path) -> None:
        """With dry_run=True, no files are created."""
        config = self._make_config()
        result = write_github_actions(tmp_path, config, dry_run=True)

        assert len(result) == 2
        workflows_dir = tmp_path / ".github" / "workflows"
        assert not workflows_dir.exists()

    def test_overwrites_existing_with_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Existing files are overwritten with a warning logged."""
        config = self._make_config()
        workflows_dir = tmp_path / ".github" / "workflows"
        workflows_dir.mkdir(parents=True)
        (workflows_dir / "label-new-issues.yml").write_text("old content")

        with caplog.at_level(logging.WARNING):
            write_github_actions(tmp_path, config)

        assert "Overwriting" in caplog.text
        # File should have new content
        content = (workflows_dir / "label-new-issues.yml").read_text()
        assert "old content" not in content

    def test_creates_workflows_directory(self, tmp_path: Path) -> None:
        """Creates .github/workflows/ if it doesn't exist."""
        config = self._make_config()
        assert not (tmp_path / ".github").exists()

        write_github_actions(tmp_path, config)

        assert (tmp_path / ".github" / "workflows").is_dir()

    def test_returns_file_paths(self, tmp_path: Path) -> None:
        """Returns list of written file paths as strings."""
        config = self._make_config()
        result = write_github_actions(tmp_path, config)

        assert any("label-new-issues.yml" in p for p in result)
        assert any("approve-command.yml" in p for p in result)

    def test_approve_embeds_bundled_ignore_status_names(self, tmp_path: Path) -> None:
        """The approve workflow embeds the bundled ignore_status names."""
        config = load_labels_config(get_labels_config_path())
        write_github_actions(tmp_path, config)
        content = (
            tmp_path / ".github" / "workflows" / "approve-command.yml"
        ).read_text(encoding="utf-8")
        names = [n.lower() for n in get_ignore_status_label_names(config)]
        assert names
        assert f"const ignoreStatus = {json.dumps(names)};" in _script(content)

    def test_written_files_have_no_crlf_bytes(self, tmp_path: Path) -> None:
        """Written workflow files contain no CRLF bytes."""
        config = self._make_config()
        write_github_actions(tmp_path, config)
        workflows_dir = tmp_path / ".github" / "workflows"
        for name in ("label-new-issues.yml", "approve-command.yml"):
            assert b"\r" not in (workflows_dir / name).read_bytes()


class TestWriteGithubActionsIssueConversation:
    """write_github_actions() writes analyse-command.yml only with the flag."""

    @pytest.fixture
    def config(self) -> dict[str, Any]:
        """Return the bundled labels config."""
        return load_labels_config(get_labels_config_path())

    def test_default_has_no_analyse_file(
        self, tmp_path: Path, config: dict[str, Any]
    ) -> None:
        """Without the flag only the two base workflows are written."""
        result = write_github_actions(tmp_path, config)

        assert len(result) == 2
        assert not any("analyse-command.yml" in p for p in result)
        assert not (tmp_path / ".github" / "workflows" / "analyse-command.yml").exists()

    def test_flag_writes_analyse_file(
        self, tmp_path: Path, config: dict[str, Any]
    ) -> None:
        """With the flag the analyse workflow uses the bundled label names."""
        result = write_github_actions(tmp_path, config, issue_conversation=True)

        assert len(result) == 3
        path = tmp_path / ".github" / "workflows" / "analyse-command.yml"
        assert str(path) in result
        content = path.read_text(encoding="utf-8")
        assert content == _bundled_analyse_yml()
        script = _analyse_script(content)
        sources_line = next(
            line for line in script.splitlines() if line.startswith("const sources = ")
        )
        sources = json.loads(
            sources_line.removeprefix("const sources = ").removesuffix(";")
        )
        assert sources[0] == "status-01:created"
        assert sources[-1].startswith("status-11f-mcp:")
        assert "status-11:issue-analysis-bot" not in sources
        assert "status-11i:issue-analysing" not in sources
        assert '"/analyse": "status-11:issue-analysis-bot"' in script
        assert b"\r" not in path.read_bytes()

    def test_flag_off_leaves_existing_file(
        self,
        tmp_path: Path,
        config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Flag off and the file present: file unchanged, one note logged."""
        workflows_dir = tmp_path / ".github" / "workflows"
        workflows_dir.mkdir(parents=True)
        path = workflows_dir / "analyse-command.yml"
        path.write_text("old content", encoding="utf-8")

        with caplog.at_level(logging.DEBUG):
            result = write_github_actions(tmp_path, config)

        assert len(result) == 2
        assert path.read_text(encoding="utf-8") == "old content"
        notes = [r for r in caplog.records if "left unchanged" in r.getMessage()]
        assert len(notes) == 1
        assert "issue_conversation is not on" in notes[0].getMessage()

    def test_dry_run_with_flag(self, tmp_path: Path, config: dict[str, Any]) -> None:
        """Dry run with the flag lists the analyse path and writes nothing."""
        result = write_github_actions(
            tmp_path, config, dry_run=True, issue_conversation=True
        )

        assert len(result) == 3
        assert any("analyse-command.yml" in p for p in result)
        assert not (tmp_path / ".github").exists()


class TestGeneratedWorkflowsConsistency:
    """Committed workflows and doc snippets match the generator output."""

    @pytest.fixture
    def generated(self, tmp_path: Path) -> dict[str, str]:
        """Generate workflows from the repo's labels config into tmp_path."""
        config = load_labels_config(get_labels_config_path())
        write_github_actions(tmp_path, config)
        workflows_dir = tmp_path / ".github" / "workflows"
        return {
            name: (workflows_dir / name).read_text(encoding="utf-8")
            for name in _WORKFLOW_NAMES
        }

    @pytest.mark.parametrize("name", _WORKFLOW_NAMES)
    def test_committed_workflow_matches_generator(
        self, generated: dict[str, str], name: str
    ) -> None:
        """Committed workflow file equals the generator output."""
        committed = (REPO_ROOT / ".github" / "workflows" / name).read_text(
            encoding="utf-8"
        )
        assert committed == generated[name]

    def test_committed_analyse_workflow_matches_generator(self) -> None:
        """A committed analyse workflow equals the generator output with the flag."""
        path = REPO_ROOT / ".github" / "workflows" / "analyse-command.yml"
        if not path.exists():
            pytest.skip("analyse-command.yml is not committed in this repository")
        assert path.read_text(encoding="utf-8") == _bundled_analyse_yml()

    @pytest.mark.parametrize("doc", _DOC_FILES)
    @pytest.mark.parametrize("name", _WORKFLOW_NAMES)
    def test_doc_contains_generator_output(
        self, generated: dict[str, str], doc: str, name: str
    ) -> None:
        """Doc snippet contains the exact generator output."""
        content = (REPO_ROOT / doc).read_text(encoding="utf-8")
        assert generated[name] in content
