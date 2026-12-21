"""Tests for the /analyse_auto command in the generated analyse-command.yml.

Both commands share one Action; its script maps the exact comment text to the
status label that queues the analysis.
"""

import json
import logging
from pathlib import Path
from typing import Any

import pytest
import yaml

from mcp_coder.cli.commands.define_labels_actions import (
    generate_analyse_command_yml,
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

_TARGETS_PREFIX = "const targets = "
_SOURCES_PREFIX = "const sources = "


def _config() -> dict[str, Any]:
    return load_labels_config(get_labels_config_path())


def _bundled_yml() -> str:
    """Return the analyse workflow generated from the bundled labels config."""
    config = _config()
    id_to_name = build_label_lookups(config)["id_to_name"]
    return generate_analyse_command_yml(
        [id_to_name[i] for i in COMMAND_SOURCE_LABEL_IDS],
        {cmd: id_to_name[i] for cmd, i in COMMAND_TARGET_LABEL_IDS.items()},
        get_ignore_status_label_names(config),
    )


def _script(content: str) -> str:
    parsed = yaml.safe_load(content)
    script: str = parsed["jobs"]["handle-analyse"]["steps"][0]["with"]["script"]
    return script


def _json_const(script: str, prefix: str) -> Any:
    line = next(line for line in script.splitlines() if line.startswith(prefix))
    return json.loads(line.removeprefix(prefix).removesuffix(";"))


class TestAnalyseAutoCommand:
    """The bundled analyse workflow handles /analyse and /analyse_auto."""

    def test_table_holds_both_commands(self) -> None:
        targets = _json_const(_script(_bundled_yml()), _TARGETS_PREFIX)
        assert targets == {
            "/analyse": "status-11:issue-analysis-bot",
            "/analyse_auto": "status-11a:issue-analysis-auto-bot",
        }

    def test_exact_lookup(self) -> None:
        script = _script(_bundled_yml())
        assert "if (!Object.hasOwn(targets, command)) {" in script
        assert "const target = targets[command];" in script
        assert "startsWith" not in script.split("const target =")[0]
        assert "includes(command)" not in script

    def test_command_table_constant(self) -> None:
        assert COMMAND_TARGET_LABEL_IDS == {
            "/analyse": "issue_analysis_bot",
            "/analyse_auto": "issue_analysis_auto_bot",
        }

    def test_sources_shared_by_both_commands(self) -> None:
        sources = _json_const(_script(_bundled_yml()), _SOURCES_PREFIX)
        assert sources
        assert not any(s.startswith(("status-11a:", "status-11ai:")) for s in sources)
        assert "status-11:issue-analysis-bot" not in sources

    def test_job_condition_covers_both_commands(self) -> None:
        cond = yaml.safe_load(_bundled_yml())["jobs"]["handle-analyse"]["if"]
        assert "contains(github.event.comment.body, '/analyse')" in cond

    def test_success_reply_confirms_status_only(self) -> None:
        """Success reply names the status; GitHub can't know whether a bot picks it up."""
        assert "the bot starts" not in _script(_bundled_yml())

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_write_github_actions_one_file(self, tmp_path: Path, dry_run: bool) -> None:
        result = write_github_actions(
            tmp_path, _config(), dry_run=dry_run, issue_conversation=True
        )

        analyse = [p for p in result if "analyse" in Path(p).name]
        assert [Path(p).name for p in analyse] == ["analyse-command.yml"]
        if not dry_run:
            content = Path(analyse[0]).read_text(encoding="utf-8")
            assert content == _bundled_yml()
            assert '"/analyse_auto": "status-11a:issue-analysis-auto-bot"' in content


_NOT_SET_UP = "/analyse is not set up"


def _not_set_up_records(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if _NOT_SET_UP in r.getMessage()]


class TestAnalyseNotSetUpLine:
    """With the flag off and no analyse-command.yml, one line says /analyse is off."""

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_flag_off_no_file_prints_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture, dry_run: bool
    ) -> None:
        caplog.set_level(logging.DEBUG)

        result = write_github_actions(tmp_path, _config(), dry_run=dry_run)

        assert len(_not_set_up_records(caplog)) == 1
        assert not any("analyse" in Path(p).name for p in result)
        assert not (tmp_path / ".github" / "workflows" / "analyse-command.yml").exists()

    def test_flag_off_existing_file_no_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        workflows = tmp_path / ".github" / "workflows"
        workflows.mkdir(parents=True)
        (workflows / "analyse-command.yml").write_text("old", encoding="utf-8")
        caplog.set_level(logging.DEBUG)

        write_github_actions(tmp_path, _config())

        assert not _not_set_up_records(caplog)

    def test_flag_on_no_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)

        write_github_actions(tmp_path, _config(), issue_conversation=True)

        assert not _not_set_up_records(caplog)
