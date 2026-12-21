"""Tests for the ``[vscodeclaude] extra_mcp_config`` session-start check.

``session_setup.subprocess.run`` is patched by string target with a recording
fake that returns a ``SimpleNamespace``; this module must not import
``subprocess`` (see the ``subprocess_isolation`` import contract).
"""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude import session_setup
from mcp_coder.workflows.vscodeclaude.templates import UNTRUSTED_REVIEW_PROMPT
from mcp_coder.workflows.vscodeclaude.types import SessionSpec, write_session_spec

_GETTER_TARGET = "mcp_coder.workflows.vscodeclaude.session_setup.get_config_values"
_RUN_TARGET = "mcp_coder.workflows.vscodeclaude.session_setup.subprocess.run"
_KEY = ("vscodeclaude", "extra_mcp_config")


def _make_spec(
    *,
    commands: list[str] | None = None,
    is_intervention: bool = False,
    untrusted_body: bool = False,
) -> SessionSpec:
    return SessionSpec(
        issue_number=123,
        title="Fix the bug",
        repo="owner/repo",
        status="status-07:code-review",
        issue_url="https://github.com/owner/repo/issues/123",
        emoji="🔧",
        commands=commands if commands is not None else ["mcp-coder implement"],
        timeout=300,
        mcp_config=".mcp.json",
        mcp_coder_install_path="/coord",
        skip_github_install=False,
        is_intervention=is_intervention,
        untrusted_body=untrusted_body,
    )


def _set_extra(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    """Make the config getter return ``value`` for ``extra_mcp_config``."""
    monkeypatch.setattr(
        _GETTER_TARGET,
        lambda keys: {(s, k): value if (s, k) == _KEY else None for s, k, _ in keys},
    )


def _raise_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _getter(_keys: Any) -> Any:
        raise ValueError("Config error in config.toml")

    monkeypatch.setattr(_GETTER_TARGET, _getter)


def _write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _write_repo_config(cwd: Path) -> Path:
    return _write_json(cwd / ".mcp.json", {"mcpServers": {"a": {}}})


def _write_extra(path: Path) -> Path:
    return _write_json(path, {"mcpServers": {"wiki": {}}})


def _check(spec: SessionSpec, cwd: Path) -> str | None:
    return session_setup._extra_mcp_config(  # pylint: disable=protected-access
        spec, cwd
    )


class _FakeRun:
    """Recording stand-in for ``subprocess.run``."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        self.calls.append(list(argv))
        return SimpleNamespace(returncode=0, stdout="", stderr="")


@pytest.fixture()
def fake_run(monkeypatch: pytest.MonkeyPatch) -> _FakeRun:
    fake = _FakeRun()
    monkeypatch.setattr(_RUN_TARGET, fake)
    return fake


@pytest.fixture()
def prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    recorded: list[str] = []
    monkeypatch.setattr("builtins.input", lambda msg="": recorded.append(msg))
    return recorded


class TestExtraMcpConfig:
    """``_extra_mcp_config`` returns the checked path, ``None``, or raises."""

    def test_unset_returns_none(self, tmp_path: Path) -> None:
        _write_repo_config(tmp_path)
        assert _check(_make_spec(), tmp_path) is None

    def test_valid_absolute_file_returns_path(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _write_repo_config(tmp_path)
        extra = _write_extra(tmp_path / "extra.json")
        _set_extra(monkeypatch, str(extra))
        assert _check(_make_spec(), tmp_path) == str(extra)

    def test_tilde_expanded(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
        _write_repo_config(tmp_path)
        _write_extra(tmp_path / "extra.json")
        _set_extra(monkeypatch, "~/extra.json")

        result = _check(_make_spec(), tmp_path)

        assert result is not None
        assert Path(result).is_absolute()
        assert Path(result) == tmp_path / "extra.json"

    def test_env_var_expanded(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("EXTRA_MCP_TEST_DIR", str(tmp_path))
        _write_repo_config(tmp_path)
        _write_extra(tmp_path / "extra.json")
        _set_extra(monkeypatch, "$EXTRA_MCP_TEST_DIR/extra.json")

        result = _check(_make_spec(), tmp_path)

        assert result is not None
        assert Path(result) == tmp_path / "extra.json"

    def test_unknown_env_var_stays_literal_and_is_relative(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.delenv("UNKNOWN_EXTRA_MCP_VAR", raising=False)
        _write_repo_config(tmp_path)
        _set_extra(monkeypatch, "$UNKNOWN_EXTRA_MCP_VAR/extra.json")

        with pytest.raises(ValueError, match=r"\$UNKNOWN_EXTRA_MCP_VAR"):
            _check(_make_spec(), tmp_path)

    def test_relative_path_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _write_repo_config(tmp_path)
        _set_extra(monkeypatch, "extra.json")

        with pytest.raises(ValueError) as excinfo:
            _check(_make_spec(), tmp_path)

        assert "extra.json" in str(excinfo.value)
        assert "extra_mcp_config" in str(excinfo.value)

    def test_missing_file_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _write_repo_config(tmp_path)
        _set_extra(monkeypatch, str(tmp_path / "missing.json"))

        with pytest.raises(ValueError, match="missing.json"):
            _check(_make_spec(), tmp_path)

    def test_non_json_file_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _write_repo_config(tmp_path)
        broken = tmp_path / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        _set_extra(monkeypatch, str(broken))

        with pytest.raises(ValueError, match="broken.json"):
            _check(_make_spec(), tmp_path)

    def test_no_servers_warns_and_returns_path(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_repo_config(tmp_path)
        empty = _write_json(tmp_path / "empty.json", {})
        _set_extra(monkeypatch, str(empty))

        assert _check(_make_spec(), tmp_path) == str(empty)
        assert "WARNING:" in capsys.readouterr().out

    def test_shared_server_name_raises(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _write_repo_config(tmp_path)
        extra = _write_json(tmp_path / "extra.json", {"mcpServers": {"a": {}}})
        _set_extra(monkeypatch, str(extra))

        with pytest.raises(ValueError) as excinfo:
            _check(_make_spec(), tmp_path)

        message = str(excinfo.value)
        assert "'a'" in message
        assert ".mcp.json" in message
        assert str(extra) in message

    def test_repo_file_missing_skips_shared_check(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        extra = _write_extra(tmp_path / "extra.json")
        _set_extra(monkeypatch, str(extra))
        assert _check(_make_spec(), tmp_path) == str(extra)

    def test_untrusted_body_returns_none_without_reading(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _set_extra(monkeypatch, str(tmp_path / "missing.json"))
        assert _check(_make_spec(untrusted_body=True), tmp_path) is None

    def test_issue_spec_without_claude_returns_none(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _set_extra(monkeypatch, str(tmp_path / "missing.json"))
        assert _check(_make_spec(commands=[]), tmp_path) is None


class TestRunSessionExtraMcpConfig:
    """``run_session`` stops before setup on a broken extra config."""

    def test_missing_file_stops_session(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_repo_config(tmp_path)
        _set_extra(monkeypatch, str(tmp_path / "missing.json"))
        write_session_spec(tmp_path, _make_spec())

        session_setup.run_session(tmp_path)

        out = capsys.readouterr().out
        assert fake_run.calls == []
        assert "ERROR:" in out
        assert "missing.json" in out
        assert len(prompts) == 1

    def test_config_error_stops_session(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_repo_config(tmp_path)
        _raise_config_error(monkeypatch)
        write_session_spec(tmp_path, _make_spec())

        session_setup.run_session(tmp_path)

        out = capsys.readouterr().out
        assert fake_run.calls == []
        assert "ERROR:" in out
        assert "Config error" in out
        assert len(prompts) == 1

    def test_untrusted_session_ignores_config_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_repo_config(tmp_path)
        _raise_config_error(monkeypatch)
        write_session_spec(tmp_path, _make_spec(untrusted_body=True))

        session_setup.run_session(tmp_path)

        assert "ERROR:" not in capsys.readouterr().out
        assert prompts == []
        assert len(fake_run.calls) == 2
        assert fake_run.calls[0][1] == "setup"
        claude = fake_run.calls[1]
        assert claude[0] == "claude"
        assert claude[-1] == UNTRUSTED_REVIEW_PROMPT

    def test_valid_file_reaches_claude_argv(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_repo_config(tmp_path)
        extra = _write_extra(tmp_path / "extra.json")
        _set_extra(monkeypatch, str(extra))
        write_session_spec(tmp_path, _make_spec(commands=["mcp-coder implement"]))

        session_setup.run_session(tmp_path)

        assert prompts == []
        claude = fake_run.calls[-1]
        assert claude[0] == "claude"
        assert claude[claude.index(".mcp.json") + 1] == str(extra)
