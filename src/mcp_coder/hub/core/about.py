"""Build the Help → About text and the two startup log lines, without Qt.

The Qt versions are passed in by the UI, so this module stays importable
without PySide6. Every lookup that fails renders ``unknown``; ``build_about``
never raises. The install path comes from ``find_spec("mcp_coder")`` rather
than ``import mcp_coder``: the hub has no tach dependency on the root package.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mcp_coder.mcp_workspace_git import get_latest_commit_sha
from mcp_coder.utils.user_config import get_config_file_path

from . import log_handlers
from .settings import default_settings_path

_UNKNOWN = "unknown"
_NOT_SET = "not set"


class _DistributionLike(Protocol):
    """The part of ``importlib.metadata.Distribution`` read here."""

    def read_text(self, filename: str) -> str | None:
        """Return the text of a metadata file, or ``None`` when missing."""


@dataclass(frozen=True)
class AboutInfo:
    """About dialog text and the two startup log lines."""

    text: str
    log_lines: tuple[str, str]


def _mcp_coder_distributions() -> Iterable[_DistributionLike]:
    """Return every installed ``mcp-coder`` distribution entry."""
    return importlib.metadata.distributions(name="mcp-coder")


def version_commit(version: str) -> str | None:
    """Return the ``+g<sha>`` commit of a setuptools-scm version, else ``None``."""
    _, sep, local = version.partition("+g")
    if not sep:
        return None
    return local.split(".", 1)[0] or None


def _package_dir() -> Path | None:
    """Return the folder holding the ``mcp_coder`` package (``src`` if editable)."""
    spec = importlib.util.find_spec("mcp_coder")
    if spec is None or spec.origin is None:
        return None
    return Path(spec.origin).resolve().parent.parent


def _install_kind(
    distributions: Callable[[], Iterable[_DistributionLike]],
) -> tuple[str, str | None]:
    """Return ``(kind, commit_id)`` from the first ``direct_url.json`` found.

    ``kind`` is ``editable``, ``git``, ``installed`` (no ``direct_url.json``,
    e.g. PyPI) or ``unknown`` (unparseable file).
    """
    for dist in distributions():
        raw = dist.read_text("direct_url.json")
        if raw is None:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            return _UNKNOWN, None
        if not isinstance(data, dict):
            return _UNKNOWN, None
        dir_info = data.get("dir_info")
        if isinstance(dir_info, dict) and dir_info.get("editable"):
            return "editable", None
        vcs_info = data.get("vcs_info")
        if isinstance(vcs_info, dict):
            commit_id = vcs_info.get("commit_id")
            return "git", commit_id if isinstance(commit_id, str) else None
        return "installed", None
    return "installed", None


def _version(version: Callable[[str], str], name: str) -> str:
    """Return the installed version of ``name``, or ``unknown``."""
    try:
        return version(name)
    except importlib.metadata.PackageNotFoundError:
        return _UNKNOWN


def _head(head_sha: Callable[[Path], str | None], package_dir: Path | None) -> str:
    """Return the first 9 chars of the checkout's HEAD, or ``unknown``."""
    if package_dir is None:
        return _UNKNOWN
    try:
        sha = head_sha(package_dir.parent)
    except Exception:  # pylint: disable=broad-exception-caught
        return _UNKNOWN
    return sha[:9] if sha else _UNKNOWN


def _install_text(
    distributions: Callable[[], Iterable[_DistributionLike]],
    head_sha: Callable[[Path], str | None],
    mcp_coder_version: str,
) -> str:
    """Return how and where ``mcp-coder`` is installed, as one line."""
    kind, commit_id = _install_kind(distributions)
    package_dir = _package_dir()
    location = str(package_dir) if package_dir is not None else _UNKNOWN
    if kind == "editable":
        return f"editable → {location} (HEAD {_head(head_sha, package_dir)})"
    if kind == "git":
        commit = (commit_id or "")[:9] or version_commit(mcp_coder_version) or _UNKNOWN
        return f"installed (git {commit}) → {location}"
    return f"{kind} → {location}"


def build_about(
    pyside_version: str,
    qt_version: str,
    *,
    version: Callable[[str], str] = importlib.metadata.version,
    distributions: Callable[[], Iterable[_DistributionLike]] = _mcp_coder_distributions,
    environ: Mapping[str, str] | None = None,
    head_sha: Callable[[Path], str | None] = get_latest_commit_sha,
) -> AboutInfo:
    """Build the About text and the startup log lines.

    Args:
        pyside_version: ``PySide6.__version__``.
        qt_version: ``QtCore.qVersion()``.
        version: Installed-version lookup by distribution name.
        distributions: Installed ``mcp-coder`` distribution entries.
        environ: Environment variables; ``None`` reads ``os.environ``.
        head_sha: HEAD lookup for a git checkout folder.

    Returns:
        The dialog text and the two log lines.
    """
    env = os.environ if environ is None else environ
    mcp_coder_version = _version(version, "mcp-coder")
    commit = version_commit(mcp_coder_version)
    commit_suffix = f" (commit {commit})" if commit else ""
    python_version = platform.python_version()
    install = _install_text(distributions, head_sha, mcp_coder_version)

    version_lines = [
        f"mcp-coder: {mcp_coder_version}{commit_suffix}",
        f"mcp-coder-utils: {_version(version, 'mcp-coder-utils')}",
        f"mcp-workspace: {_version(version, 'mcp-workspace')}",
        f"Python: {python_version}",
        f"PySide6: {pyside_version}",
        f"Qt: {qt_version}",
    ]
    environment_lines = [
        f"Python interpreter: {sys.executable}",
        f"Environment root: {sys.prefix}",
        f"mcp-coder: {install}",
        f"MCP_CODER_VENV_DIR: {env.get('MCP_CODER_VENV_DIR') or _NOT_SET}",
        f"VIRTUAL_ENV: {env.get('VIRTUAL_ENV') or _NOT_SET}",
        f"Logs folder: {log_handlers.hub_log_path().parent}",
        f"Hub settings: {default_settings_path()}",
        f"User config: {get_config_file_path()}",
    ]
    text = "\n".join(
        ["Version", *(f"  {line}" for line in version_lines)]
        + ["", "Environment", *(f"  {line}" for line in environment_lines)]
    )
    log_lines = (
        f"mcp-coder hub {mcp_coder_version} (Python {python_version}, Qt {qt_version})",
        f"environment: {sys.prefix}, mcp-coder {install}",
    )
    return AboutInfo(text=text, log_lines=log_lines)
