"""Tests for the install settings of pyproject_config (install-from-github, extras, post-install checks)."""

import logging
from pathlib import Path

import pytest

from mcp_coder.config.toml_utils import TomlReadError
from mcp_coder.utils.pyproject_config import (
    PythonInstallDefaults,
    get_github_install_config,
    get_install_extras,
    get_post_install_checks,
    get_python_install_defaults,
)

MALFORMED_TOML = "this is not valid toml {{{"


class TestGetGithubInstallConfig:
    """Tests for get_github_install_config."""

    def test_returns_packages_and_no_deps(self, tmp_path: Path) -> None:
        """Both packages and packages-no-deps are returned."""
        (tmp_path / "pyproject.toml").write_text(
            """\
[tool.mcp-coder.install-from-github]
packages = ["pkg-a @ git+https://example.com/a.git"]
packages-no-deps = ["pkg-b @ git+https://example.com/b.git"]
""",
            encoding="utf-8",
        )
        config = get_github_install_config(tmp_path)
        assert config.packages == ["pkg-a @ git+https://example.com/a.git"]
        assert config.packages_no_deps == ["pkg-b @ git+https://example.com/b.git"]

    def test_returns_empty_when_section_missing(self, tmp_path: Path) -> None:
        """Missing [tool.mcp-coder.install-from-github] returns empty lists."""
        (tmp_path / "pyproject.toml").write_text(
            "[project]\nname = 'test'\n", encoding="utf-8"
        )
        config = get_github_install_config(tmp_path)
        assert config.packages == []
        assert config.packages_no_deps == []

    def test_returns_empty_when_file_missing(self, tmp_path: Path) -> None:
        """No pyproject.toml returns empty lists."""
        config = get_github_install_config(tmp_path)
        assert config.packages == []
        assert config.packages_no_deps == []

    def test_returns_empty_when_lists_empty(self, tmp_path: Path) -> None:
        """Section exists but lists are empty."""
        (tmp_path / "pyproject.toml").write_text(
            """\
[tool.mcp-coder.install-from-github]
packages = []
packages-no-deps = []
""",
            encoding="utf-8",
        )
        config = get_github_install_config(tmp_path)
        assert config.packages == []
        assert config.packages_no_deps == []

    def test_returns_packages_when_only_packages_declared(self, tmp_path: Path) -> None:
        """Only the packages key is set."""
        (tmp_path / "pyproject.toml").write_text(
            """\
[tool.mcp-coder.install-from-github]
packages = ["pkg-a @ git+https://example.com/a.git"]
""",
            encoding="utf-8",
        )
        config = get_github_install_config(tmp_path)
        assert config.packages == ["pkg-a @ git+https://example.com/a.git"]
        assert config.packages_no_deps == []

    def test_returns_no_deps_when_only_no_deps_declared(self, tmp_path: Path) -> None:
        """Only the packages-no-deps key is set."""
        (tmp_path / "pyproject.toml").write_text(
            """\
[tool.mcp-coder.install-from-github]
packages-no-deps = ["pkg-b @ git+https://example.com/b.git"]
""",
            encoding="utf-8",
        )
        config = get_github_install_config(tmp_path)
        assert config.packages == []
        assert config.packages_no_deps == ["pkg-b @ git+https://example.com/b.git"]

    @pytest.mark.parametrize("key", ["packages", "packages-no-deps"])
    def test_raises_when_value_is_a_bare_string(self, tmp_path: Path, key: str) -> None:
        """A string instead of a list is rejected, naming the file and the key.

        The installer concatenates these onto a uv argv, so a bare string would
        otherwise surface as a TypeError mid-install.
        """
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install-from-github]\n"
            f'{key} = "pkg-a @ git+https://example.com/a.git"\n',
            encoding="utf-8",
        )
        with pytest.raises(ValueError) as exc_info:
            get_github_install_config(tmp_path)
        message = str(exc_info.value)
        assert key in message
        assert "pyproject.toml" in message
        assert "list of strings" in message

    @pytest.mark.parametrize("key", ["packages", "packages-no-deps"])
    def test_raises_when_list_holds_a_non_string(
        self, tmp_path: Path, key: str
    ) -> None:
        """A list with a non-string entry is rejected too."""
        (tmp_path / "pyproject.toml").write_text(
            f'[tool.mcp-coder.install-from-github]\n{key} = ["pkg-a", 42]\n',
            encoding="utf-8",
        )
        with pytest.raises(ValueError) as exc_info:
            get_github_install_config(tmp_path)
        assert key in str(exc_info.value)


class TestGetInstallExtras:
    """Tests for get_install_extras."""

    def test_returns_declared_value(self, tmp_path: Path) -> None:
        """A declared extras value is returned unparsed."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\nextras = 'dev,mlflow'\n", encoding="utf-8"
        )
        assert get_install_extras(tmp_path) == "dev,mlflow"

    def test_returns_none_when_key_missing(self, tmp_path: Path) -> None:
        """Section present without the key returns None."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\n", encoding="utf-8"
        )
        assert get_install_extras(tmp_path) is None

    def test_returns_none_when_section_missing(self, tmp_path: Path) -> None:
        """Missing [tool.mcp-coder.install] returns None."""
        (tmp_path / "pyproject.toml").write_text(
            "[project]\nname = 'test'\n", encoding="utf-8"
        )
        assert get_install_extras(tmp_path) is None

    def test_returns_none_when_file_missing(self, tmp_path: Path) -> None:
        """No pyproject.toml returns None."""
        assert get_install_extras(tmp_path) is None

    def test_returns_none_for_malformed_file_lax(self, tmp_path: Path) -> None:
        """Malformed TOML returns None when lax."""
        (tmp_path / "pyproject.toml").write_text(MALFORMED_TOML, encoding="utf-8")
        assert get_install_extras(tmp_path) is None

    def test_raises_for_malformed_file_strict(self, tmp_path: Path) -> None:
        """Malformed TOML raises when strict."""
        (tmp_path / "pyproject.toml").write_text(MALFORMED_TOML, encoding="utf-8")
        with pytest.raises(ValueError, match="pyproject.toml"):
            get_install_extras(tmp_path, strict=True)

    def test_empty_string_is_distinct_from_none(self, tmp_path: Path) -> None:
        """An explicit empty extras value is honoured, not treated as absent."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\nextras = ''\n", encoding="utf-8"
        )
        assert get_install_extras(tmp_path) == ""

    def test_raises_for_non_string_value_strict(self, tmp_path: Path) -> None:
        """A list-valued extras is a target-repo error, not an install spec."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\nextras = ['dev']\n", encoding="utf-8"
        )
        with pytest.raises(ValueError) as exc_info:
            get_install_extras(tmp_path, strict=True)
        message = str(exc_info.value)
        assert str(tmp_path / "pyproject.toml") in message
        assert "extras" in message
        assert "list" in message

    def test_returns_none_for_non_string_value_lax(self, tmp_path: Path) -> None:
        """Lax callers treat a mistyped value as not declared."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\nextras = true\n", encoding="utf-8"
        )
        assert get_install_extras(tmp_path) is None


_MALFORMED_POST_INSTALL_CHECKS = [
    pytest.param("'mcp-coder --version'", "'mcp-coder --version'", id="string"),
    pytest.param(
        "['mcp-coder', '--version']",
        "['mcp-coder', '--version']",
        id="list_of_strings",
    ),
    pytest.param("[[]]", "[[]]", id="empty_inner_list"),
    pytest.param("[['mcp-coder', 1]]", "[['mcp-coder', 1]]", id="non_string_element"),
]


class TestGetPostInstallChecks:
    """Tests for get_post_install_checks."""

    def test_returns_declared_checks_in_order(self, tmp_path: Path) -> None:
        """A valid list of argv lists becomes a tuple of tuples, order kept."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\n"
            "post_install_checks = [\n"
            "    ['mcp-coder', '--version'],\n"
            "    ['mcp-workspace', '--help'],\n"
            "]\n",
            encoding="utf-8",
        )
        assert get_post_install_checks(tmp_path) == (
            ("mcp-coder", "--version"),
            ("mcp-workspace", "--help"),
        )

    def test_returns_empty_when_key_missing(self, tmp_path: Path) -> None:
        """Section present without the key returns ()."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\n", encoding="utf-8"
        )
        assert get_post_install_checks(tmp_path) == ()

    def test_returns_empty_when_section_missing(self, tmp_path: Path) -> None:
        """Missing [tool.mcp-coder.install] returns ()."""
        (tmp_path / "pyproject.toml").write_text(
            "[project]\nname = 'test'\n", encoding="utf-8"
        )
        assert get_post_install_checks(tmp_path) == ()

    def test_returns_empty_when_file_missing(self, tmp_path: Path) -> None:
        """No pyproject.toml returns ()."""
        assert get_post_install_checks(tmp_path) == ()

    def test_returns_empty_for_empty_list(self, tmp_path: Path) -> None:
        """An explicit empty list declares no checks."""
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.install]\npost_install_checks = []\n", encoding="utf-8"
        )
        assert get_post_install_checks(tmp_path, strict=True) == ()

    @pytest.mark.parametrize(
        ("toml_value", "repr_fragment"), _MALFORMED_POST_INSTALL_CHECKS
    )
    def test_raises_for_malformed_value_strict(
        self, tmp_path: Path, toml_value: str, repr_fragment: str
    ) -> None:
        """Strict mode names the file, the key and the offending value."""
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.mcp-coder.install]\npost_install_checks = {toml_value}\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError) as exc_info:
            get_post_install_checks(tmp_path, strict=True)
        message = str(exc_info.value)
        assert str(tmp_path / "pyproject.toml") in message
        assert "post_install_checks" in message
        assert repr_fragment in message

    @pytest.mark.parametrize(
        ("toml_value", "repr_fragment"), _MALFORMED_POST_INSTALL_CHECKS
    )
    def test_returns_empty_and_warns_for_malformed_value_lax(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        toml_value: str,
        repr_fragment: str,
    ) -> None:
        """Lax callers get () and a warning naming the key."""
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.mcp-coder.install]\npost_install_checks = {toml_value}\n",
            encoding="utf-8",
        )
        with caplog.at_level(logging.WARNING):
            assert get_post_install_checks(tmp_path) == ()
        assert "post_install_checks" in caplog.text
        assert repr_fragment in caplog.text


_NON_TABLE_INSTALL = [
    pytest.param("tool = 1\n", "'tool'", id="tool_int"),
    pytest.param("[tool]\nmcp-coder = 1\n", "'mcp-coder'", id="mcp_coder_int"),
    pytest.param("[tool.mcp-coder]\ninstall = 1\n", "'install'", id="install_int"),
]


@pytest.mark.parametrize(("content", "key"), _NON_TABLE_INSTALL)
class TestNonTableInstall:
    """A non-table tool / mcp-coder / install: absent when lax, error when strict."""

    def test_install_extras_lax_is_none(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        content: str,
        key: str,  # pylint: disable=unused-argument
    ) -> None:
        """Lax callers read no extras, without a warning."""
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        with caplog.at_level(logging.WARNING):
            assert get_install_extras(tmp_path) is None
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    def test_post_install_checks_lax_is_empty(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        content: str,
        key: str,  # pylint: disable=unused-argument
    ) -> None:
        """Lax callers read no checks, without a warning."""
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        with caplog.at_level(logging.WARNING):
            assert get_post_install_checks(tmp_path) == ()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    def test_install_extras_strict_raises(
        self, tmp_path: Path, content: str, key: str
    ) -> None:
        """Strict get_install_extras names the file and the non-table key."""
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        with pytest.raises(ValueError) as exc_info:
            get_install_extras(tmp_path, strict=True)
        message = str(exc_info.value)
        assert str(tmp_path / "pyproject.toml") in message
        assert key in message

    def test_post_install_checks_strict_raises(
        self, tmp_path: Path, content: str, key: str
    ) -> None:
        """Strict get_post_install_checks names the file and the non-table key."""
        (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
        with pytest.raises(ValueError) as exc_info:
            get_post_install_checks(tmp_path, strict=True)
        message = str(exc_info.value)
        assert str(tmp_path / "pyproject.toml") in message
        assert key in message


_NON_TABLE_GITHUB = [
    pytest.param("tool = 1\n", "'tool'", id="tool_int"),
    pytest.param("[tool]\nmcp-coder = 1\n", "'mcp-coder'", id="mcp_coder_int"),
    pytest.param(
        "[tool.mcp-coder]\ninstall-from-github = 1\n",
        "'install-from-github'",
        id="install_from_github_int",
    ),
]


@pytest.mark.parametrize(("content", "key"), _NON_TABLE_GITHUB)
def test_github_install_config_non_table_raises(
    tmp_path: Path, content: str, key: str
) -> None:
    """A non-table level raises a ValueError naming the file and the key."""
    (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError) as exc_info:
        get_github_install_config(tmp_path)
    message = str(exc_info.value)
    assert str(tmp_path / "pyproject.toml") in message
    assert key in message


_BUILD_SYSTEM = (
    '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'
)

_PYTHON_INSTALL_SHAPES = [
    pytest.param(
        f'[project]\nname = "x"\n[project.optional-dependencies]\ntest = ["pytest"]\n'
        f"{_BUILD_SYSTEM}",
        {},
        ("none", "required"),
        id="project_build_system_extras_test",
    ),
    pytest.param(
        '[project]\nname = "x"\n[project.optional-dependencies]\nDev = ["pytest"]\n',
        {},
        ("dev", "try"),
        id="project_extra_Dev_no_build_system",
    ),
    pytest.param(
        '[project]\nname = "x"\n[project.optional-dependencies]\n"Dev_Tools.x" = []\n',
        {},
        ("none", "try"),
        id="project_extra_normalised_not_dev",
    ),
    pytest.param(
        '[project]\nname = "x"\ndynamic = ["optional-dependencies"]\n',
        {},
        ("dev", "try"),
        id="project_dynamic_extras_no_build_system",
    ),
    pytest.param(
        f'[project]\nname = "x"\ndynamic = ["optional-dependencies"]\n{_BUILD_SYSTEM}',
        {},
        ("dev", "required"),
        id="project_dynamic_extras_build_system",
    ),
    pytest.param(
        "[tool.ruff]\nline-length = 88\n",
        {},
        ("none", "skip"),
        id="tool_settings_only",
    ),
    pytest.param(
        '[dependency-groups]\ndev = ["pytest"]\n',
        {},
        ("none", "skip"),
        id="dependency_groups_only",
    ),
    pytest.param(
        '[tool.uv.workspace]\nmembers = ["packages/*"]\n',
        {},
        ("dev", "skip"),
        id="uv_workspace_no_project",
    ),
    pytest.param(_BUILD_SYSTEM, {}, ("dev_fails", "required"), id="build_system_only"),
    pytest.param(
        '[tool.poetry]\nname = "x"\n',
        {},
        ("dev_fails", "required"),
        id="poetry",
    ),
    pytest.param(
        "[tool.ruff]\n",
        {"setup.py": "from setuptools import setup\nsetup()\n"},
        ("dev_fails", "required"),
        id="setup_py",
    ),
    pytest.param(
        "[tool.ruff]\n",
        {"setup.cfg": "[metadata]\nname = x\n"},
        ("dev_fails", "required"),
        id="setup_cfg_metadata",
    ),
    pytest.param(
        "[tool.ruff]\n",
        {"setup.cfg": "[flake8]\nmax-line-length = 88\n\n  [options]  \n"},
        ("dev_fails", "required"),
        id="setup_cfg_options_indented",
    ),
    pytest.param(
        "[tool.ruff]\n",
        {"setup.cfg": "[flake8]\nmax-line-length = 88\n"},
        ("none", "skip"),
        id="setup_cfg_flake8_only",
    ),
    pytest.param(
        f'[project]\nname = "x"\n[project.optional-dependencies]\ntest = ["pytest"]\n'
        f"{_BUILD_SYSTEM}[tool.uv]\npackage = false\n",
        {},
        ("none", "skip"),
        id="uv_package_false",
    ),
    pytest.param(
        'project = "x"\n[tool.ruff]\n',
        {},
        ("none", "skip"),
        id="project_not_a_table",
    ),
    pytest.param(
        'tool = 1\n[project]\nname = "x"\ndynamic = "optional-dependencies"\n'
        "optional-dependencies = 1\n",
        {},
        ("none", "try"),
        id="non_table_tool_dynamic_and_extras",
    ),
]


class TestGetPythonInstallDefaults:
    """Tests for get_python_install_defaults."""

    def test_no_pyproject_installs_dev_editable(self, tmp_path: Path) -> None:
        """Without pyproject.toml the install keeps dev and the required re-link."""
        assert get_python_install_defaults(tmp_path) == PythonInstallDefaults(
            extras_outcome="dev", editable="required"
        )

    @pytest.mark.parametrize(("pyproject", "files", "expected"), _PYTHON_INSTALL_SHAPES)
    def test_classifies_project_shape(
        self,
        tmp_path: Path,
        pyproject: str,
        files: dict[str, str],
        expected: tuple[str, str],
    ) -> None:
        """Each project shape maps to its extras outcome and editable mode."""
        (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
        for name, text in files.items():
            (tmp_path / name).write_text(text, encoding="utf-8")
        result = get_python_install_defaults(tmp_path)
        assert (result.extras_outcome, result.editable) == expected

    def test_malformed_toml_raises(self, tmp_path: Path) -> None:
        """Invalid TOML fails early, naming the file."""
        (tmp_path / "pyproject.toml").write_text(MALFORMED_TOML, encoding="utf-8")
        with pytest.raises(TomlReadError, match="pyproject.toml"):
            get_python_install_defaults(tmp_path)
