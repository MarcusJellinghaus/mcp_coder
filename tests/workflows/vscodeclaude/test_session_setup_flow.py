"""Flow tests for ``session_setup`` orchestration + ``main``.

Every impure call funnels through ``session_setup.subprocess.run``, patched at a
single point via ``_FakeRun``. Tests assert ordered argv, env propagation,
session-id threading, non-fatal middle steps, and ``main``'s graceful exit-0.
"""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude import session_setup
from mcp_coder.workflows.vscodeclaude.types import (
    SessionSpec,
    write_session_spec,
)

_MCP_VARS = (
    "MCP_CODER_VENV_PATH",
    "MCP_CODER_PROJECT_DIR",
    "MCP_CODER_VENV_DIR",
)


def _make_spec(
    *,
    commands: list[str] | None = None,
    is_intervention: bool = False,
    skip_github_install: bool = False,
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
        skip_github_install=skip_github_install,
        is_intervention=is_intervention,
    )


class _FakeRun:
    """Recording stand-in for ``subprocess.run``.

    Records ``(argv, kwargs)`` per call and returns a ``CompletedProcess`` whose
    stdout is ``stdout`` and whose returncode comes from ``returncodes`` (keyed
    by 0-based call index, defaulting to 0).
    """

    def __init__(
        self,
        *,
        stdout: str = "sid-abc\n",
        stderr: str = "",
        returncodes: dict[int, int] | None = None,
    ) -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self._stdout = stdout
        self._stderr = stderr
        self._returncodes = returncodes or {}

    def __call__(
        self, argv: list[str], **kwargs: Any
    ) -> "subprocess.CompletedProcess[str]":
        index = len(self.calls)
        self.calls.append((list(argv), kwargs))
        return subprocess.CompletedProcess(
            argv,
            self._returncodes.get(index, 0),
            stdout=self._stdout,
            stderr=self._stderr,
        )

    def argvs(self) -> list[list[str]]:
        return [argv for argv, _ in self.calls]


# String target avoids typed attribute access on the module's re-exported
# ``subprocess`` (mypy ``no-implicit-reexport``) while patching the single
# impure symbol.
_RUN_TARGET = "mcp_coder.workflows.vscodeclaude.session_setup.subprocess.run"


def _patch_run(monkeypatch: pytest.MonkeyPatch, fake: _FakeRun) -> _FakeRun:
    monkeypatch.setattr(_RUN_TARGET, fake)
    return fake


def _is_setup(argv: list[str]) -> bool:
    # Positional: the subcommand always follows the mcp-coder executable, so a
    # spec command that merely contains the token cannot be mistaken for it.
    return len(argv) > 1 and argv[1] == "setup"


def _make_venv_python(cwd: Path) -> None:
    """Create the interpreter file of ``<cwd>/.venv`` for the host platform."""
    python = cwd / ".venv" / "Scripts" / "python.exe"
    if sys.platform != "win32":
        python = cwd / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")


def _is_claude(argv: list[str]) -> bool:
    return argv[0] == "claude"


def _is_prompt(argv: list[str]) -> bool:
    return "prompt" in argv and not _is_claude(argv)


@pytest.fixture()
def fake_run(monkeypatch: pytest.MonkeyPatch) -> _FakeRun:
    return _patch_run(monkeypatch, _FakeRun())


def _make_repo_spec() -> SessionSpec:
    """Spec of a repo session without an issue."""
    return SessionSpec(
        issue_number=None,
        title="",
        repo="coder",
        status="",
        issue_url="https://github.com/owner/coder",
        emoji="📋",
        commands=[],
        timeout=300,
        mcp_config=".mcp.json",
        mcp_coder_install_path="/coord",
        skip_github_install=False,
        is_intervention=False,
    )


class TestNoIssueSession:
    """A spec without an issue runs a bare ``claude`` under a repo banner."""

    def test_banner_names_repo_without_issue(self) -> None:
        banner = session_setup.render_banner(_make_repo_spec())
        assert "coder" in banner
        assert "https://github.com/owner/coder" in banner
        assert "Issue #" not in banner
        assert "INTERVENTION" not in banner

    def test_orchestrate_runs_bare_claude(self, fake_run: _FakeRun) -> None:
        spec = _make_repo_spec()
        session_setup.orchestrate(spec, Path("/proj"), {})
        assert fake_run.argvs() == [session_setup.build_claude_argv(spec)]

    def test_issue_spec_without_commands_runs_nothing(self, fake_run: _FakeRun) -> None:
        session_setup.orchestrate(_make_spec(commands=[]), Path("/proj"), {})
        assert fake_run.calls == []

    def test_settings_scanned_and_errors_stop(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        scans: list[Path] = []
        prompts: list[str] = []

        def _scan(cwd: Path, **_kwargs: Any) -> tuple[list[Any], list[str]]:
            scans.append(cwd)
            return [SimpleNamespace(message="MCP_CODER_VENV_DIR overridden")], []

        monkeypatch.setattr(session_setup, "scan_claude_settings_env", _scan)
        monkeypatch.setattr("builtins.input", lambda msg="": prompts.append(msg))

        ok = session_setup._claude_settings_ok(  # pylint: disable=protected-access
            _make_repo_spec(), Path("/proj")
        )

        assert ok is False
        assert scans == [Path("/proj")]
        assert len(prompts) == 1
        assert "MCP_CODER_VENV_DIR overridden" in capsys.readouterr().out


class TestOrchestrateIntervention:
    """Intervention specs launch a single bare ``claude``."""

    def test_single_bare_claude_no_prompt(self, fake_run: _FakeRun) -> None:
        session_setup.orchestrate(
            _make_spec(is_intervention=True), Path("/proj"), {"X": "1"}
        )
        assert len(fake_run.calls) == 1
        argv = fake_run.argvs()[0]
        assert _is_claude(argv)
        assert "--strict-mcp-config" in argv
        assert not any(_is_prompt(a) for a in fake_run.argvs())

    def test_banner_includes_intervention_warning(
        self, capsys: pytest.CaptureFixture[str], tmp_path: Path, fake_run: _FakeRun
    ) -> None:
        write_session_spec(tmp_path, _make_spec(is_intervention=True))
        session_setup.run_session(tmp_path)
        out = capsys.readouterr().out
        assert "INTERVENTION MODE" in out

    def test_normal_banner_omits_warning(
        self, capsys: pytest.CaptureFixture[str], tmp_path: Path, fake_run: _FakeRun
    ) -> None:
        write_session_spec(tmp_path, _make_spec(is_intervention=False))
        session_setup.run_session(tmp_path)
        out = capsys.readouterr().out
        assert "INTERVENTION MODE" not in out


class TestOrchestrateCommandShapes:
    """0/1/multi command shapes drive the expected subprocess sequence."""

    def test_zero_commands_only_venv(self, fake_run: _FakeRun) -> None:
        session_setup.orchestrate(_make_spec(commands=[]), Path("/proj"), {})
        assert fake_run.calls == []

    def test_one_command_single_interactive_claude(self, fake_run: _FakeRun) -> None:
        session_setup.orchestrate(
            _make_spec(commands=["mcp-coder implement"]), Path("/proj"), {}
        )
        assert len(fake_run.calls) == 1
        argv = fake_run.argvs()[0]
        assert _is_claude(argv)
        assert argv[-1] == "mcp-coder implement 123"
        assert "--resume" not in argv

    def test_multi_command_order_and_id_threading(self, fake_run: _FakeRun) -> None:
        spec = _make_spec(
            commands=["mcp-coder implement", "mcp-coder verify", "mcp-coder commit"]
        )
        session_setup.orchestrate(spec, Path("/proj"), {})

        argvs = fake_run.argvs()
        assert len(argvs) == 3
        first, middle, last = argvs

        # First step: automated prompt that captures the session id.
        assert _is_prompt(first)
        assert "--output-format" in first
        assert "mcp-coder implement 123" in first

        # Middle step: resumes captured id, non-interactive prompt.
        assert _is_prompt(middle)
        assert middle[middle.index("--session-id") + 1] == "sid-abc"

        # Last step: interactive claude resuming the captured id.
        assert _is_claude(last)
        assert last[last.index("--resume") + 1] == "sid-abc"
        assert last[-1] == "mcp-coder commit"

    def test_one_command_check_branch_status_has_no_issue(
        self, fake_run: _FakeRun
    ) -> None:
        session_setup.orchestrate(
            _make_spec(commands=["/check_branch_status"]), Path("/proj"), {}
        )
        assert len(fake_run.calls) == 1
        argv = fake_run.argvs()[0]
        assert _is_claude(argv)
        assert argv[-1] == "/check_branch_status"

    def test_multi_command_first_check_branch_status_has_no_issue(
        self, fake_run: _FakeRun
    ) -> None:
        spec = _make_spec(
            commands=["/check_branch_status", "mcp-coder verify", "mcp-coder commit"]
        )
        session_setup.orchestrate(spec, Path("/proj"), {})

        first = fake_run.argvs()[0]
        assert _is_prompt(first)
        assert "--output-format" in first
        assert "/check_branch_status" in first
        assert "/check_branch_status 123" not in first


def _assert_extra_after_repo_config(argv: list[str], extra: str) -> None:
    index = argv.index(".mcp.json")
    assert argv[index + 1] == extra


class TestOrchestrateExtraMcpConfig:
    """Interactive ``claude`` launches get the extra path; automated steps don't."""

    @pytest.mark.parametrize(
        ("commands", "is_intervention"),
        [
            (["mcp-coder implement"], True),
            (["mcp-coder implement"], False),
            (["mcp-coder implement", "mcp-coder verify", "mcp-coder commit"], False),
        ],
        ids=["intervention", "single", "multi"],
    )
    def test_extra_only_on_claude_argv(
        self,
        fake_run: _FakeRun,
        tmp_path: Path,
        commands: list[str],
        is_intervention: bool,
    ) -> None:
        extra = str(tmp_path / "extra.json")
        spec = _make_spec(commands=commands, is_intervention=is_intervention)
        session_setup.orchestrate(spec, Path("/proj"), {}, extra_mcp_config=extra)

        argvs = fake_run.argvs()
        claude_argvs = [argv for argv in argvs if _is_claude(argv)]
        assert len(claude_argvs) == 1
        for argv in claude_argvs:
            _assert_extra_after_repo_config(argv, extra)
        for argv in argvs:
            if _is_prompt(argv):
                assert extra not in argv

    def test_repo_session_bare_claude_has_extra(
        self, fake_run: _FakeRun, tmp_path: Path
    ) -> None:
        extra = str(tmp_path / "extra.json")
        session_setup.orchestrate(
            _make_repo_spec(), Path("/proj"), {}, extra_mcp_config=extra
        )

        argvs = fake_run.argvs()
        assert len(argvs) == 1
        assert _is_claude(argvs[0])
        _assert_extra_after_repo_config(argvs[0], extra)


class TestSessionIdCapture:
    """``run_first_step`` parses stdout as the session id."""

    def test_captures_trimmed_stdout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeRun(stdout="abc123\n")
        _patch_run(monkeypatch, fake)
        session_id = session_setup.run_first_step(
            _make_spec(), "mcp-coder implement", {}, Path("/proj")
        )
        assert session_id == "abc123"
        # First step must capture output.
        assert fake.calls[0][1]["capture_output"] is True
        assert fake.calls[0][1]["text"] is True

    def test_empty_stdout_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeRun(stdout="   \n")
        _patch_run(monkeypatch, fake)
        with pytest.raises(RuntimeError):
            session_setup.run_first_step(
                _make_spec(), "mcp-coder implement", {}, Path("/proj")
            )

    def test_empty_session_id_surfaces_stderr(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Empty session id surfaces the captured stderr and returncode."""
        fake = _FakeRun(
            stdout="",
            stderr="boom: mcp-coder blew up\n",
            returncodes={0: 2},
        )
        _patch_run(monkeypatch, fake)
        with pytest.raises(RuntimeError) as excinfo:
            session_setup.run_first_step(
                _make_spec(), "mcp-coder implement", {}, Path("/proj")
            )
        # Real cause is visible in the exception message ...
        assert "boom: mcp-coder blew up" in str(excinfo.value)
        assert "returncode=2" in str(excinfo.value)
        # ... and echoed to stderr for the operator.
        assert "boom: mcp-coder blew up" in capsys.readouterr().err


class TestMiddleStepNonFatal:
    """A non-zero middle step warns but the flow still reaches the last claude."""

    def test_warns_and_continues(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Calls: [0] first-step capture, [1] middle (fails), [2] last claude.
        fake = _FakeRun(returncodes={1: 1})
        _patch_run(monkeypatch, fake)
        spec = _make_spec(
            commands=["mcp-coder implement", "mcp-coder verify", "mcp-coder commit"]
        )
        session_setup.orchestrate(spec, Path("/proj"), {})

        out = capsys.readouterr().out
        assert "Step 2 encountered an error. Continuing..." in out
        # Flow still reached the final interactive claude.
        assert _is_claude(fake.argvs()[-1])


class TestEnvPropagation:
    """Every subprocess call carries the shared env and the string cwd."""

    def test_env_and_cwd_on_every_call(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        fake = _FakeRun()
        _patch_run(monkeypatch, fake)
        write_session_spec(
            tmp_path,
            _make_spec(
                commands=[
                    "mcp-coder implement",
                    "mcp-coder verify",
                    "mcp-coder commit",
                ]
            ),
        )
        session_setup.run_session(tmp_path)

        assert fake.calls  # sanity
        for _argv, kwargs in fake.calls:
            env = kwargs["env"]
            for var in _MCP_VARS:
                assert var in env
            assert kwargs["cwd"] == str(tmp_path)

    def test_setup_env_has_no_virtual_env(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Setup runs without the project venv overlay or an inherited one."""
        fake = _FakeRun()
        _patch_run(monkeypatch, fake)
        monkeypatch.setenv("VIRTUAL_ENV", "/inherited/venv")
        _make_venv_python(tmp_path)
        write_session_spec(tmp_path, _make_spec(commands=[]))
        session_setup.run_session(tmp_path)

        setup_calls = [(argv, kwargs) for argv, kwargs in fake.calls if _is_setup(argv)]
        assert len(setup_calls) == 1
        _argv, kwargs = setup_calls[0]
        assert "VIRTUAL_ENV" not in kwargs["env"]
        assert kwargs["check"] is True

    def test_session_env_built_after_setup(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """A venv created by setup is overlaid on the orchestrate env."""
        fake = _FakeRun()

        def _run(argv: list[str], **kwargs: Any) -> "subprocess.CompletedProcess[str]":
            if _is_setup(argv):
                _make_venv_python(tmp_path)
            return fake(argv, **kwargs)

        monkeypatch.setattr(_RUN_TARGET, _run)
        write_session_spec(tmp_path, _make_spec(commands=["mcp-coder implement"]))
        session_setup.run_session(tmp_path)

        assert len(fake.calls) == 2
        assert "VIRTUAL_ENV" not in fake.calls[0][1]["env"]
        assert fake.calls[1][1]["env"]["VIRTUAL_ENV"] == str(tmp_path / ".venv")


class TestRunSessionProvisioning:
    """``run_session`` sets up the project before orchestrating."""

    def test_setup_runs_first(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        fake = _FakeRun()
        _patch_run(monkeypatch, fake)
        write_session_spec(tmp_path, _make_spec(commands=["mcp-coder implement"]))
        session_setup.run_session(tmp_path)

        assert _is_setup(fake.argvs()[0])
        assert _is_claude(fake.argvs()[1])


def _write_project_settings(cwd: Path, text: str) -> None:
    """Write ``<cwd>/.claude/settings.json`` with ``text`` as content."""
    settings = cwd / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(text, encoding="utf-8")


_GUARDED_SETTINGS = '{"env": {"MCP_CODER_VENV_DIR": "/elsewhere"}}'


class TestRunSessionClaudeSettingsCheck:
    """``run_session`` stops before setup when Claude settings override a var."""

    @pytest.fixture()
    def prompts(self, monkeypatch: pytest.MonkeyPatch) -> list[str]:
        recorded: list[str] = []
        monkeypatch.setattr("builtins.input", lambda msg="": recorded.append(msg))
        return recorded

    def test_finding_stops_before_setup(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_project_settings(tmp_path, _GUARDED_SETTINGS)
        write_session_spec(tmp_path, _make_spec(commands=["mcp-coder implement"]))

        session_setup.run_session(tmp_path)

        out = capsys.readouterr().out
        assert fake_run.calls == []
        assert "ERROR:" in out
        assert "MCP_CODER_VENV_DIR" in out
        assert "settings.json" in out
        assert len(prompts) == 1

    def test_zero_commands_not_checked(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_project_settings(tmp_path, _GUARDED_SETTINGS)
        write_session_spec(tmp_path, _make_spec(commands=[]))

        session_setup.run_session(tmp_path)

        assert len(fake_run.calls) == 1
        assert _is_setup(fake_run.argvs()[0])
        assert "ERROR:" not in capsys.readouterr().out
        assert prompts == []

    def test_intervention_finding_stops(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_project_settings(tmp_path, _GUARDED_SETTINGS)
        write_session_spec(tmp_path, _make_spec(commands=[], is_intervention=True))

        session_setup.run_session(tmp_path)

        assert fake_run.calls == []
        assert "MCP_CODER_VENV_DIR" in capsys.readouterr().out
        assert len(prompts) == 1

    def test_malformed_settings_warns_and_continues(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        fake_run: _FakeRun,
        prompts: list[str],
    ) -> None:
        _write_project_settings(tmp_path, "{not json")
        write_session_spec(tmp_path, _make_spec(commands=["mcp-coder implement"]))

        session_setup.run_session(tmp_path)

        out = capsys.readouterr().out
        assert "WARNING:" in out
        assert "settings.json" in out
        assert _is_setup(fake_run.argvs()[0])
        assert _is_claude(fake_run.argvs()[1])
        assert prompts == []


class TestMainGracefulExit:
    """``main`` prompts once and exits 0 on any expected failure."""

    def test_read_spec_failure_exits_zero_and_prompts(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        prompts: list[str] = []
        monkeypatch.setattr("builtins.input", lambda msg="": prompts.append(msg))

        def _boom(_cwd: Path) -> SessionSpec:
            raise FileNotFoundError("no spec")

        monkeypatch.setattr(session_setup, "read_session_spec", _boom)

        with pytest.raises(SystemExit) as excinfo:
            session_setup.main([str(tmp_path)])

        assert excinfo.value.code == 0
        assert len(prompts) == 1

    def test_success_path_returns_without_prompt(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_run: _FakeRun
    ) -> None:
        prompts: list[str] = []
        monkeypatch.setattr("builtins.input", lambda msg="": prompts.append(msg))
        write_session_spec(tmp_path, _make_spec(commands=[]))

        session_setup.main([str(tmp_path)])

        assert prompts == []


class TestUtf8BeforeBanner:
    """UTF-8 stdout is forced before the banner prints."""

    def test_force_utf8_precedes_banner(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_run: _FakeRun
    ) -> None:
        order: list[str] = []
        monkeypatch.setattr(
            session_setup, "_force_utf8_stdout", lambda: order.append("utf8")
        )
        real_render = session_setup.render_banner

        def _spy_render(spec: SessionSpec) -> str:
            order.append("banner")
            return real_render(spec)

        monkeypatch.setattr(session_setup, "render_banner", _spy_render)
        write_session_spec(tmp_path, _make_spec(commands=[]))

        session_setup.main([str(tmp_path)])

        assert order == ["utf8", "banner"]
