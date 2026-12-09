"""Unit tests for mcp_coder.jenkins_tools.download_log (JenkinsClient mocked)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.jenkins_operations import JenkinsError
from mcp_coder.jenkins_operations import client as client_module
from mcp_coder.jenkins_operations import credentials as credentials_module
from mcp_coder.jenkins_tools import download_log as jenkins_download_log
from tests.jenkins_tools.conftest import _FULL_CONFIG


def test_writes_log_and_prints_path(
    client: MagicMock, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "log.txt"
    client.get_console_output.return_value = "log ✓"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 0
    client.get_console_output.assert_called_once_with("A/B/job", 5)
    assert target.read_text(encoding="utf-8") == "log ✓"
    assert capsys.readouterr().out.strip() == str(target)


def test_log_written_byte_exact(client: MagicMock, tmp_path: Path) -> None:
    target = tmp_path / "log.txt"
    client.get_console_output.return_value = "a\r\nb\rc\n"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 0
    assert target.read_bytes() == b"a\r\nb\rc\n"


def test_creates_missing_parent_dirs(client: MagicMock, tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "log.txt"
    client.get_console_output.return_value = "log text"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == "log text"


def test_overwrites_existing_file(client: MagicMock, tmp_path: Path) -> None:
    target = tmp_path / "log.txt"
    target.write_text("old content that is longer", encoding="utf-8")
    client.get_console_output.return_value = "new"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == "new"


def test_jenkins_error_returns_1_and_writes_nothing(
    client: MagicMock, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "a" / "b" / "log.txt"
    client.get_console_output.side_effect = JenkinsError("build not found")
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 1
    assert "build not found" in capsys.readouterr().err
    assert not (tmp_path / "a").exists()


def test_output_file_is_directory_returns_1(
    client: MagicMock, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "existing_dir"
    target.mkdir()
    client.get_console_output.return_value = "log text"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 1
    assert "existing_dir" in capsys.readouterr().err


def test_missing_config_returns_1(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        credentials_module,
        "get_jenkins_config",
        lambda: {**_FULL_CONFIG, "username": None},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    target = tmp_path / "log.txt"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 1
    assert "JENKINS_USER" in capsys.readouterr().err
    client_cls.assert_not_called()


def test_blank_token_returns_1(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        credentials_module,
        "get_jenkins_config",
        lambda: {**_FULL_CONFIG, "api_token": "  "},
    )
    client_cls = MagicMock()
    monkeypatch.setattr(client_module, "JenkinsClient", client_cls)
    target = tmp_path / "log.txt"
    assert jenkins_download_log.main(["A/B/job", "5", str(target)]) == 1
    err = capsys.readouterr().err
    assert "Jenkins not configured" in err
    assert "JENKINS_TOKEN" in err
    assert "Traceback" not in err
    client_cls.assert_not_called()
    assert not target.exists()


@pytest.mark.parametrize("number", ["0", "abc"])
def test_invalid_number_exits_2(number: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        jenkins_download_log.main(["A/B/job", number, str(tmp_path / "log.txt")])
    assert exc_info.value.code == 2
