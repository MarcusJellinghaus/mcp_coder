"""Project-level configuration reader for [tool.mcp-coder] settings.

``format_code`` and the ``prompts`` table are read from pyproject.toml, else
a root mcp-coder.toml. The ``install`` and ``install-from-github`` readers and
the legacy ``implement`` readers are pyproject.toml-only, as is
``get_python_install_defaults``, which classifies the project's packaging
for the local install.
For user-level configuration (API tokens, Jenkins, etc.), see user_config.py
which reads from config.toml.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..config.toml_utils import (
    find_mcp_coder_table_lenient,
    load_toml,
    mcp_coder_section,
)

logger = logging.getLogger(__name__)

_VALID_PROMPT_MODES = {"append", "replace"}


@dataclass(frozen=True)
class PromptsConfig:
    """Configuration for system and project prompts."""

    system_prompt: str | None
    project_prompt: str | None
    claude_system_prompt_mode: str


@dataclass(frozen=True)
class GitHubInstallConfig:
    """Configuration for GitHub-based package installation."""

    packages: list[str]
    packages_no_deps: list[str]


def _load_pyproject(project_dir: Path, *, strict: bool = False) -> dict[str, Any]:
    """Load and parse pyproject.toml from a project directory.

    Args:
        project_dir: Path to directory containing pyproject.toml.
        strict: Raise on a malformed or unreadable file instead of
            returning an empty dict. A missing file is never an error.

    Returns:
        Parsed TOML data, or an empty dict when the file is absent (or
        malformed and strict is False).

    Raises:
        ValueError: If strict is True and the file exists but cannot be
            read or parsed. The message names the file.
    """  # noqa: DOC502 - raised by load_toml, part of this contract
    return load_toml(project_dir / "pyproject.toml", strict=strict)


def _pyproject_section(
    project_dir: Path, table: str, *, strict: bool = False
) -> dict[str, Any]:
    """Return [tool.mcp-coder.<table>] of pyproject.toml.

    Args:
        project_dir: Path to directory containing pyproject.toml.
        table: Name of the table below [tool.mcp-coder].
        strict: Raise on a malformed file or a non-table level instead of
            returning an empty dict.

    Returns:
        The table; an empty dict when the file or a level is absent (or,
        when strict is False, malformed or not a table — without logging).

    Raises:
        TomlReadError: If strict and the file is malformed or unreadable.
        ValueError: If strict and 'tool', 'mcp-coder' or *table* is not a table.
    """  # noqa: DOC502 - raised by _load_pyproject / mcp_coder_section
    data = _load_pyproject(project_dir, strict=strict)
    try:
        return mcp_coder_section(data, str(project_dir / "pyproject.toml"), table)
    except ValueError:
        if strict:
            raise
        return {}


def get_prompts_config(project_dir: Path) -> PromptsConfig:
    """Read [tool.mcp-coder.prompts] from pyproject.toml, else mcp-coder.toml.

    The whole table comes from one file. A malformed file, the table in
    both files, or a non-table value gives the defaults plus a logged
    warning.

    Args:
        project_dir: Project root containing pyproject.toml / mcp-coder.toml.

    Returns:
        PromptsConfig with prompt paths and mode.
    """
    found = find_mcp_coder_table_lenient(project_dir, "prompts")
    source, prompts = found if found is not None else ("pyproject.toml", {})
    if not isinstance(prompts, dict):
        logger.warning(
            "Invalid [tool.mcp-coder.prompts] in %s: expected a table, got %s; "
            "using defaults",
            source,
            type(prompts).__name__,
        )
        prompts = {}
    mode = prompts.get("claude-system-prompt-mode", "append")
    if mode not in _VALID_PROMPT_MODES:
        logger.warning(
            "Invalid claude-system-prompt-mode '%s' in %s; "
            "expected 'append' or 'replace'",
            mode,
            source,
        )
    return PromptsConfig(
        system_prompt=prompts.get("system-prompt"),
        project_prompt=prompts.get("project-prompt"),
        claude_system_prompt_mode=mode,
    )


@dataclass(frozen=True)
class FormatCodeSetting:
    """[tool.mcp-coder] format_code."""

    enabled: bool  # True when absent
    source: str | None  # file the key came from; None = default


def get_format_code(project_dir: Path) -> FormatCodeSetting:
    """Read [tool.mcp-coder] format_code from pyproject.toml, else mcp-coder.toml.

    Args:
        project_dir: Project root containing pyproject.toml / mcp-coder.toml.

    Returns:
        FormatCodeSetting; enabled defaults to True (source None) when no
        file defines the key. A malformed file, or the key in both files,
        also gives the default and a logged warning.

    Raises:
        ValueError: If the value is not a bool. The message names the key
            and the file.
    """
    found = find_mcp_coder_table_lenient(project_dir, "format_code")
    if found is None:
        return FormatCodeSetting(enabled=True, source=None)
    source, value = found
    if not isinstance(value, bool):
        path = project_dir / source
        raise ValueError(
            f"Invalid [tool.mcp-coder] format_code in {path}\n"
            f"Expected true or false, got {type(value).__name__}: {value!r}"
        )
    return FormatCodeSetting(enabled=value, source=source)


def has_legacy_format_code_key(project_dir: Path) -> bool:
    """Check for the no-longer-read [tool.mcp-coder.implement] format_code key.

    Args:
        project_dir: Path to directory containing pyproject.toml.

    Returns:
        True if [tool.mcp-coder.implement] format_code is present. A
        non-table tool / mcp-coder / implement counts as absent, so a string
        or list implement is not the legacy key.
    """
    return "format_code" in _pyproject_section(project_dir, "implement")


def get_leftover_check_type_hints(project_dir: Path) -> Any | None:
    """Return the retired [tool.mcp-coder.implement] check_type_hints value.

    Args:
        project_dir: Path to directory containing pyproject.toml.

    Returns:
        The raw TOML value, or None when the key, section or file is absent
        (or the file is malformed, or tool / mcp-coder / implement is not a
        table). TOML has no null, so None means absent.
    """
    return _pyproject_section(project_dir, "implement").get("check_type_hints")


def _require_spec_list(path: Path, key: str, value: Any) -> list[str]:
    """Validate one [tool.mcp-coder.install-from-github] list value.

    Args:
        path: The pyproject.toml the value came from, named in the error.
        key: The key the value came from, named in the error.
        value: The raw TOML value.

    Returns:
        The value as a list of install specs.

    Raises:
        ValueError: If the value is not a list of strings. The message names
            the file, the key and the offending value.
    """
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ValueError(
        f"Invalid [tool.mcp-coder.install-from-github] {key} in {path}\n"
        'Expected a list of strings such as ["pkg @ git+https://host/pkg.git"], '
        f"got {type(value).__name__}: {value!r}"
    )


def get_github_install_config(project_dir: Path) -> GitHubInstallConfig:
    """Read [tool.mcp-coder.install-from-github] from pyproject.toml.

    Args:
        project_dir: Path to directory containing pyproject.toml.

    Returns:
        GitHubInstallConfig with packages and packages_no_deps lists.

    Raises:
        ValueError: If either key is declared as something other than a list
            of strings. The installer concatenates these onto a uv argv, so a
            wrong type would otherwise surface as a TypeError mid-install.
            Also if 'tool', 'mcp-coder' or 'install-from-github' is not a
            table; the message names the file and the key. A malformed
            file gives the defaults instead.
    """  # noqa: DOC502 - raised by mcp_coder_section / _require_spec_list
    path = project_dir / "pyproject.toml"
    gh = mcp_coder_section(
        _load_pyproject(project_dir), str(path), "install-from-github"
    )
    return GitHubInstallConfig(
        packages=_require_spec_list(path, "packages", gh.get("packages", [])),
        packages_no_deps=_require_spec_list(
            path, "packages-no-deps", gh.get("packages-no-deps", [])
        ),
    )


def get_install_extras(project_dir: Path, *, strict: bool = False) -> str | None:
    """Read [tool.mcp-coder.install] extras from pyproject.toml.

    Args:
        project_dir: Path to directory containing pyproject.toml.
        strict: Propagate the error for a malformed pyproject.toml or a
            non-table tool / mcp-coder / install, and reject a non-string
            extras value, instead of returning None.

    Returns:
        The declared extras string, unparsed (e.g. "dev,mlflow"), or None when
        the file, section or key is absent (or, when strict is False, the
        file is malformed or a level is not a table). An explicit empty
        string is returned as "" — the caller distinguishes it from "not
        declared".

    Raises:
        ValueError: If strict is True and extras is declared as something
            other than a string, or 'tool', 'mcp-coder' or 'install' is not
            a table. The message names the file and the key or value.
    """
    section = _pyproject_section(project_dir, "install", strict=strict)
    extras: Any = section.get("extras")
    if extras is None or isinstance(extras, str):
        return extras
    path = project_dir / "pyproject.toml"
    if strict:
        raise ValueError(
            f"Invalid [tool.mcp-coder.install] extras in {path}\n"
            f'Expected a string such as "dev" or "dev,mlflow", '
            f"got {type(extras).__name__}: {extras!r}"
        )
    logger.warning(
        "Ignoring non-string [tool.mcp-coder.install] extras in %s: %r", path, extras
    )
    return None


ExtrasOutcome = Literal["dev", "none", "dev_fails"]
EditableMode = Literal["required", "try", "skip"]

_SETUP_CFG_PACKAGE_HEADER = re.compile(r"^\s*\[(metadata|options)\]\s*$", re.MULTILINE)


@dataclass(frozen=True)
class PythonInstallDefaults:
    """What the local uv.lock-honoring install does when no extras are declared."""

    extras_outcome: ExtrasOutcome
    editable: EditableMode


def _table(value: Any) -> dict[str, Any]:
    """Treat a non-table TOML value as an absent table.

    Args:
        value: The raw TOML value.

    Returns:
        value if it is a table, else an empty dict.
    """
    return value if isinstance(value, dict) else {}


def _normalize_extra(name: str) -> str:
    """Normalise an extra name as PEP 685 does.

    Args:
        name: The extra name as written in pyproject.toml.

    Returns:
        The name lowercased, with runs of '-', '_' and '.' collapsed to '-'.
    """
    return re.sub(r"[-_.]+", "-", name).lower()


def _setup_cfg_packages(project_dir: Path) -> bool:
    """Tell whether setup.cfg declares a package ([metadata] or [options] header).

    Args:
        project_dir: Directory that may contain setup.cfg.

    Returns:
        True if setup.cfg exists and has a [metadata] or [options] header line.
    """
    path = project_dir / "setup.cfg"
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    return _SETUP_CFG_PACKAGE_HEADER.search(text) is not None


def get_python_install_defaults(project_dir: Path) -> PythonInstallDefaults:
    """Classify the project at project_dir for the `--source local --use-sync` route.

    The extras outcome applies only when no extras are declared: "dev" when
    the project offers a dev extra (or may, through dynamic metadata or a uv
    workspace), "none" when it has none, "dev_fails" when a package without
    [project] metadata cannot be checked and uv keeps rejecting dev. The
    editable mode says whether the final ``uv pip install -e`` re-link is
    required, tried, or skipped. Non-table ``project`` / ``tool`` /
    ``tool.uv`` / ``optional-dependencies`` and a non-list ``dynamic`` count
    as absent; uv reports those itself.

    Args:
        project_dir: Root of the project to install.

    Returns:
        PythonInstallDefaults; ("dev", "required") without pyproject.toml.

    Raises:
        TomlReadError: If pyproject.toml exists but cannot be read or parsed.
    """  # noqa: DOC502 - raised by _load_pyproject
    if not (project_dir / "pyproject.toml").exists():
        return PythonInstallDefaults(extras_outcome="dev", editable="required")
    data = _load_pyproject(project_dir, strict=True)
    project = _table(data.get("project"))
    tool = _table(data.get("tool"))
    uv = _table(tool.get("uv"))
    has_build_system = "build-system" in data
    is_workspace = "workspace" in uv
    packaged = (
        has_build_system
        or "poetry" in tool
        or (project_dir / "setup.py").exists()
        or _setup_cfg_packages(project_dir)
    )

    extras: ExtrasOutcome
    editable: EditableMode
    if project:
        dynamic = project.get("dynamic")
        dynamic_extras = (
            isinstance(dynamic, list) and "optional-dependencies" in dynamic
        )
        optional = _table(project.get("optional-dependencies"))
        has_dev = any(_normalize_extra(name) == "dev" for name in optional)
        extras = "dev" if dynamic_extras or has_dev else "none"
        editable = "required" if has_build_system else "try"
    else:
        extras = "dev" if is_workspace else ("dev_fails" if packaged else "none")
        editable = "required" if packaged and not is_workspace else "skip"
    if uv.get("package") is False:
        editable = "skip"
    return PythonInstallDefaults(extras_outcome=extras, editable=editable)


def get_post_install_checks(
    project_dir: Path, *, strict: bool = False
) -> tuple[tuple[str, ...], ...]:
    """Read [tool.mcp-coder.install] post_install_checks from pyproject.toml.

    Args:
        project_dir: Path to directory containing pyproject.toml.
        strict: Propagate the error for a malformed pyproject.toml or a
            non-table tool / mcp-coder / install, and reject a malformed
            post_install_checks value, instead of returning ().

    Returns:
        The declared checks as a tuple of argv tuples, in declaration order.
        () when the file, section or key is absent, the value is [], or —
        when strict is False — the file or value is malformed or a level is
        not a table.

    Raises:
        ValueError: If strict is True and post_install_checks is not a list
            of non-empty lists of strings, or 'tool', 'mcp-coder' or
            'install' is not a table. The message names the file and the key
            or value.
    """
    section = _pyproject_section(project_dir, "install", strict=strict)
    value: Any = section.get("post_install_checks")
    if value is None:
        return ()
    valid = isinstance(value, list) and all(
        isinstance(check, list) and check and all(isinstance(a, str) for a in check)
        for check in value
    )
    if valid:
        return tuple(tuple(check) for check in value)
    path = project_dir / "pyproject.toml"
    if strict:
        raise ValueError(
            f"Invalid [tool.mcp-coder.install] post_install_checks in {path}\n"
            'Expected a list of argv lists such as [["mcp-coder", "--version"]], '
            f"got {type(value).__name__}: {value!r}"
        )
    logger.warning(
        "Ignoring invalid [tool.mcp-coder.install] post_install_checks in %s: %r",
        path,
        value,
    )
    return ()
