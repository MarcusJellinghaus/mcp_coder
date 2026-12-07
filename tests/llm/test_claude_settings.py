"""Tests for the guarded-``env`` scanner in ``mcp_coder.llm.claude_settings``."""

import json
import sys
from pathlib import Path

import pytest

from mcp_coder.llm import claude_settings
from mcp_coder.llm.claude_settings import (
    GUARDED_ENV_VARS,
    ClaudeSettingsEnvError,
    EnvOverride,
    _display,
    raise_if_overridden,
    scan_claude_settings_env,
)


class _Layout:
    """Settings-file locations of one test, all below ``tmp_path``."""

    def __init__(self, root: Path) -> None:
        self.cwd = root / "proj"
        self.cwd.mkdir()
        self.home = root / "home"
        self.home.mkdir()
        self.config_dir = root / "config"
        self.managed = root / "managed" / "managed-settings.json"
        self.drop_in_dir = self.managed.parent / "managed-settings.d"
        self.local = self.cwd / ".claude" / "settings.local.json"
        self.project = self.cwd / ".claude" / "settings.json"
        self.user = self.home / ".claude" / "settings.json"

    def env(self, **extra: str) -> dict[str, str]:
        """Return an env with home set for every platform."""
        return {"USERPROFILE": str(self.home), "HOME": str(self.home), **extra}


def _write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Layout:
    lay = _Layout(tmp_path)
    monkeypatch.setattr(
        claude_settings,
        "MANAGED_SETTINGS_FILES",
        dict.fromkeys(("win32", "darwin", "linux"), lay.managed),
    )
    return lay


def _scan(
    lay: _Layout,
    *,
    settings_file: str | Path | None = None,
    env: dict[str, str] | None = None,
    platform: str = sys.platform,
) -> tuple[list[EnvOverride], list[str]]:
    return scan_claude_settings_env(
        lay.cwd,
        settings_file=settings_file,
        env=lay.env() if env is None else env,
        platform=platform,
    )


def _shown(path: Path, lay: _Layout, platform: str = sys.platform) -> str:
    return _display(path, str(lay.home), platform)


class TestClean:
    def test_no_files(self, layout: _Layout) -> None:
        assert _scan(layout) == ([], [])

    def test_no_env_block(self, layout: _Layout) -> None:
        _write(layout.project, {"permissions": {}})
        assert _scan(layout) == ([], [])

    def test_unrelated_keys_only(self, layout: _Layout) -> None:
        _write(layout.project, {"env": {"FOO": "1", "BAR": "2"}})
        assert _scan(layout) == ([], [])

    @pytest.mark.parametrize("key", ["MCP_TIMEOUT", "PATH"])
    def test_unguarded_launcher_vars(self, layout: _Layout, key: str) -> None:
        _write(layout.project, {"env": {key: "x"}})
        assert _scan(layout) == ([], [])
        assert key not in GUARDED_ENV_VARS


class TestSources:
    @pytest.mark.parametrize("key", GUARDED_ENV_VARS)
    @pytest.mark.parametrize(
        "source", ["managed", "drop_in", "settings_file", "local", "project", "user"]
    )
    def test_guarded_key_in_each_source(
        self, layout: _Layout, tmp_path: Path, source: str, key: str
    ) -> None:
        settings_file: Path | None = None
        if source == "drop_in":
            path = layout.drop_in_dir / "10-x.json"
        elif source == "settings_file":
            path = settings_file = tmp_path / "extra" / "settings.json"
        else:
            path = getattr(layout, source)
        _write(path, {"env": {key: "x"}})

        errors, warnings = _scan(layout, settings_file=settings_file)

        assert errors == [EnvOverride(_shown(path, layout), key)]
        assert not warnings

    def test_precedence_order(self, layout: _Layout, tmp_path: Path) -> None:
        extra = _write(tmp_path / "extra.json", {"env": {"VIRTUAL_ENV": "x"}})
        for path in (
            layout.user,
            layout.project,
            layout.local,
            layout.managed,
            layout.drop_in_dir / "a.json",
        ):
            _write(path, {"env": {"VIRTUAL_ENV": "x"}})

        errors, _ = _scan(layout, settings_file=extra)

        assert [e.file for e in errors] == [
            _shown(p, layout)
            for p in (
                layout.managed,
                layout.drop_in_dir / "a.json",
                extra,
                layout.local,
                layout.project,
                layout.user,
            )
        ]

    def test_drop_ins_alphabetical_after_managed(self, layout: _Layout) -> None:
        _write(layout.managed, {"env": {"VIRTUAL_ENV": "x"}})
        _write(layout.drop_in_dir / "20-b.json", {"env": {"VIRTUAL_ENV": "x"}})
        _write(layout.drop_in_dir / "10-a.json", {"env": {"VIRTUAL_ENV": "x"}})

        errors, _ = _scan(layout)

        assert [e.file for e in errors] == [
            _shown(layout.managed, layout),
            _shown(layout.drop_in_dir / "10-a.json", layout),
            _shown(layout.drop_in_dir / "20-b.json", layout),
        ]

    def test_drop_ins_ignore_hidden_and_non_json(self, layout: _Layout) -> None:
        _write(layout.drop_in_dir / ".x.json", {"env": {"VIRTUAL_ENV": "x"}})
        _write(layout.drop_in_dir / "x.txt", {"env": {"VIRTUAL_ENV": "x"}})
        assert _scan(layout) == ([], [])

    def test_missing_drop_in_dir(self, layout: _Layout) -> None:
        _write(layout.managed, {"env": {}})
        assert not layout.drop_in_dir.exists()
        assert _scan(layout) == ([], [])

    def test_claude_config_dir_wins_over_home(self, layout: _Layout) -> None:
        _write(layout.user, {"env": {"VIRTUAL_ENV": "x"}})
        config_user = _write(
            layout.config_dir / "settings.json", {"env": {"MCP_CODER_VENV_DIR": "x"}}
        )

        errors, _ = _scan(
            layout, env=layout.env(CLAUDE_CONFIG_DIR=str(layout.config_dir))
        )

        assert errors == [
            EnvOverride(_shown(config_user, layout), "MCP_CODER_VENV_DIR")
        ]

    @pytest.mark.parametrize(
        ("platform", "home_var"), [("win32", "USERPROFILE"), ("linux", "HOME")]
    )
    def test_home_variable_per_platform(
        self, layout: _Layout, platform: str, home_var: str
    ) -> None:
        _write(layout.user, {"env": {"VIRTUAL_ENV": "x"}})

        found, _ = _scan(layout, env={home_var: str(layout.home)}, platform=platform)
        other = "HOME" if home_var == "USERPROFILE" else "USERPROFILE"
        missed, _ = _scan(layout, env={other: str(layout.home)}, platform=platform)

        assert [e.key for e in found] == ["VIRTUAL_ENV"]
        assert not missed

    def test_settings_file_equal_to_local_reported_once(self, layout: _Layout) -> None:
        _write(layout.local, {"env": {"VIRTUAL_ENV": "x"}})
        errors, _ = _scan(layout, settings_file=str(layout.local))
        assert len(errors) == 1

    def test_relative_settings_file_resolved_against_cwd(self, layout: _Layout) -> None:
        path = _write(layout.cwd / "custom.json", {"env": {"VIRTUAL_ENV": "x"}})
        errors, _ = _scan(layout, settings_file="custom.json")
        assert errors == [EnvOverride(_shown(path, layout), "VIRTUAL_ENV")]


class TestMalformed:
    def test_missing_settings_file_is_silent(
        self, layout: _Layout, tmp_path: Path
    ) -> None:
        assert _scan(layout, settings_file=tmp_path / "nope.json") == ([], [])

    @pytest.mark.parametrize(
        "content", ["{not json", "[1, 2]", '"text"', '{"env": [1]}', '{"env": "x"}']
    )
    def test_one_warning_no_exception(self, layout: _Layout, content: str) -> None:
        layout.project.parent.mkdir(parents=True)
        layout.project.write_text(content, encoding="utf-8")

        errors, warnings = _scan(layout)

        assert not errors
        assert len(warnings) == 1
        assert "\n" not in warnings[0]
        assert _shown(layout.project, layout) in warnings[0]

    def test_untraversable_path_warns_and_scan_continues(
        self, layout: _Layout, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write(layout.managed, {"env": {"VIRTUAL_ENV": "x"}})
        _write(layout.project, {"env": {"MCP_CODER_VENV_DIR": "x"}})
        real_is_file = Path.is_file

        def _is_file(self: Path) -> bool:
            if self == layout.managed:
                raise PermissionError(13, "Permission denied", str(self))
            return real_is_file(self)

        monkeypatch.setattr(Path, "is_file", _is_file)

        errors, warnings = _scan(layout)

        assert errors == [
            EnvOverride(_shown(layout.project, layout), "MCP_CODER_VENV_DIR")
        ]
        assert len(warnings) == 1
        assert warnings[0].startswith(
            f"Cannot read Claude settings {_shown(layout.managed, layout)}:"
        )

    def test_bom_prefixed_file(self, layout: _Layout) -> None:
        layout.project.parent.mkdir(parents=True)
        layout.project.write_text(
            '\ufeff{"env": {"VIRTUAL_ENV": "x"}}', encoding="utf-8"
        )
        errors, warnings = _scan(layout)
        assert [e.key for e in errors] == ["VIRTUAL_ENV"]
        assert not warnings


class TestKeyCase:
    def test_win32_case_insensitive(self, layout: _Layout) -> None:
        _write(layout.project, {"env": {"virtual_env": "x"}})
        errors, _ = _scan(layout, platform="win32")
        assert errors == [
            EnvOverride(_shown(layout.project, layout, "win32"), "virtual_env")
        ]

    def test_linux_case_sensitive(self, layout: _Layout) -> None:
        _write(layout.project, {"env": {"virtual_env": "x"}})
        assert _scan(layout, platform="linux") == ([], [])


class TestMessage:
    def test_message_one_line(self) -> None:
        msg = EnvOverride("/p/.claude/settings.json", "VIRTUAL_ENV").message
        assert "\n" not in msg
        assert msg.startswith("/p/.claude/settings.json")
        assert "env.VIRTUAL_ENV" in msg
        assert "remove the key" in msg

    def test_file_under_home_shown_with_tilde(self, layout: _Layout) -> None:
        _write(layout.user, {"env": {"VIRTUAL_ENV": "x"}})
        errors, _ = _scan(layout)
        sep = "\\" if sys.platform == "win32" else "/"
        assert errors[0].file == f"~{sep}.claude{sep}settings.json"
        assert errors[0].message.startswith("~")


@pytest.mark.parametrize(
    ("path", "home", "platform", "expected"),
    [
        (
            r"C:\Users\bobby\proj\.claude\settings.json",
            r"C:\Users\bob",
            "win32",
            r"C:\Users\bobby\proj\.claude\settings.json",
        ),
        (
            r"C:\Users\Bob\.claude\settings.json",
            r"C:\Users\bob",
            "win32",
            r"~\.claude\settings.json",
        ),
        (r"C:\Users\bob", r"C:\Users\bob", "win32", "~"),
        ("/home/bobby/x.json", "/home/bob", "linux", "/home/bobby/x.json"),
        (
            "/home/bob/.claude/settings.json",
            "/home/bob",
            "linux",
            "~/.claude/settings.json",
        ),
        ("/etc/x.json", None, "linux", "/etc/x.json"),
    ],
)
def test_display(path: str, home: str | None, platform: str, expected: str) -> None:
    assert _display(path, home, platform) == expected


class TestRaiseIfOverridden:
    def test_raises_with_more_count(self, layout: _Layout) -> None:
        _write(layout.project, {"env": {"VIRTUAL_ENV": "x", "MCP_CODER_VENV_DIR": "y"}})

        with pytest.raises(ClaudeSettingsEnvError) as exc_info:
            raise_if_overridden(layout.cwd, settings_file=None, env=layout.env())

        assert isinstance(exc_info.value, RuntimeError)
        text = str(exc_info.value)
        assert "env.VIRTUAL_ENV" in text
        assert text.endswith("(+1 more)")

    def test_single_finding_no_more_suffix(self, layout: _Layout) -> None:
        _write(layout.project, {"env": {"VIRTUAL_ENV": "x"}})
        with pytest.raises(ClaudeSettingsEnvError) as exc_info:
            raise_if_overridden(layout.cwd, settings_file=None, env=layout.env())
        assert "more)" not in str(exc_info.value)

    def test_returns_warnings_when_clean(self, layout: _Layout) -> None:
        layout.project.parent.mkdir(parents=True)
        layout.project.write_text("{bad", encoding="utf-8")

        warnings = raise_if_overridden(layout.cwd, settings_file=None, env=layout.env())

        assert len(warnings) == 1
