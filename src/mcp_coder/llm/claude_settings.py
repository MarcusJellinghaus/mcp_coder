r"""Claude environment-variable defaults and the guarded-``env`` scanner.

Single source of truth for env vars consumed by the Claude CLI
(``MCP_TIMEOUT_MS``, ``DISABLE_AUTOUPDATER_DEFAULT``), and for the check that
no Claude settings file overrides a variable the launchers set.

Claude Code applies the ``env`` block of its settings files on top of the
environment it inherits and passes the result on to MCP servers and shells.
A settings file that sets one of ``GUARDED_ENV_VARS`` silently replaces the
launcher's value, e.g. MCP tools then run with the wrong interpreter.
``MCP_TIMEOUT`` and ``PATH`` are deliberately not guarded: overriding them
does not redirect the tools to another environment, and users set them
legitimately.

Sources scanned, highest Claude Code precedence first:

1. Managed settings file (``MANAGED_SETTINGS_FILES``), then every ``*.json``
   in ``managed-settings.d/`` next to it, in alphabetical order, hidden files
   ignored.
2. The ``--settings`` file, where mcp-coder passes one.
3. ``<cwd>/.claude/settings.local.json``
4. ``<cwd>/.claude/settings.json``
5. User settings: ``$CLAUDE_CONFIG_DIR/settings.json``, else
   ``<home>/.claude/settings.json`` (home = ``USERPROFILE`` on Windows,
   ``HOME`` elsewhere).

Managed settings, checked against
https://code.claude.com/docs/en/managed-settings:

- Windows: ``C:\Program Files\ClaudeCode\managed-settings.json``.
  Claude Code does not read the legacy path
  ``C:\ProgramData\ClaudeCode\managed-settings.json``; it is not scanned.
- macOS: ``/Library/Application Support/ClaudeCode/managed-settings.json``.
- Linux and WSL: ``/etc/claude-code/managed-settings.json``.
- The drop-in directory ``managed-settings.d/`` is read after the file and
  ``env`` blocks merge key by key, so its files are scanned too.
- Not file-based, not scanned: server-managed settings, MDM / macOS
  configuration profiles, the Windows registry
  (``HKLM`` / ``HKCU\SOFTWARE\Policies\ClaudeCode``), ``policyHelper`` and
  SDK ``managedSettings``.

The scanner is pure: every input (cwd, ``--settings`` file, env, platform) is
passed in. Missing files are skipped silently; unreadable or malformed files
are reported as warnings, never raised.
"""

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import NamedTuple

MCP_TIMEOUT_MS: str = "30000"
DISABLE_AUTOUPDATER_DEFAULT: str = "1"

GUARDED_ENV_VARS: tuple[str, ...] = (
    "VIRTUAL_ENV",
    "MCP_CODER_VENV_PATH",
    "MCP_CODER_VENV_DIR",
    "MCP_CODER_PROJECT_DIR",
)

MANAGED_SETTINGS_FILES: dict[str, Path] = {
    "win32": Path(r"C:\Program Files\ClaudeCode\managed-settings.json"),
    "darwin": Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    "linux": Path("/etc/claude-code/managed-settings.json"),
}


class ClaudeSettingsEnvError(RuntimeError):
    """A Claude settings file overrides a variable the launchers set."""


class EnvOverride(NamedTuple):
    """One guarded key found in the ``env`` block of a settings file.

    Attributes:
        file: Display path of the settings file, home shown as ``~``.
        key: The key as written in the file.
    """

    file: str
    key: str

    @property
    def message(self) -> str:
        """One-line description naming the file and the key to remove."""
        return f"{self.file}: env.{self.key} overrides the launcher's value; remove the key"


def _display(path: str | PurePath, home: str | None, platform: str) -> str:
    r"""Return ``path`` with a leading ``home`` shown as ``~``.

    Compares path components (case-insensitively on Windows), so a sibling
    such as ``C:\Users\bobby`` is not shortened for home ``C:\Users\bob``.
    """
    flavour: type[PurePath] = PureWindowsPath if platform == "win32" else PurePosixPath
    pure = flavour(str(path))
    if home:
        base = flavour(home)
        if pure.is_relative_to(base):
            rest = pure.relative_to(base)
            if not rest.parts:
                return "~"
            sep = "\\" if platform == "win32" else "/"
            return f"~{sep}{rest}"
    return str(pure)


def _is_guarded(key: str, platform: str) -> bool:
    """Return whether ``key`` is guarded: exact on POSIX, any case on Windows."""
    return (key.upper() if platform == "win32" else key) in GUARDED_ENV_VARS


def _drop_ins(managed: Path) -> list[Path]:
    """Return the non-hidden ``*.json`` files of ``managed-settings.d/``, sorted."""
    try:
        found = (managed.parent / "managed-settings.d").glob("*.json")
        return sorted(p for p in found if not p.name.startswith("."))
    except OSError:
        return []


def _sources(
    cwd: Path,
    settings_file: str | Path | None,
    env: Mapping[str, str],
    platform: str,
) -> list[Path]:
    """Return the settings files Claude Code reads, highest precedence first."""
    managed = MANAGED_SETTINGS_FILES.get(platform, MANAGED_SETTINGS_FILES["linux"])
    home = env.get("USERPROFILE" if platform == "win32" else "HOME")
    config_dir = env.get("CLAUDE_CONFIG_DIR")
    user: Path | None = None
    if config_dir:
        user = Path(config_dir) / "settings.json"
    elif home:
        user = Path(home) / ".claude" / "settings.json"
    candidates = [
        managed,
        *_drop_ins(managed),
        cwd / settings_file if settings_file else None,
        cwd / ".claude" / "settings.local.json",
        cwd / ".claude" / "settings.json",
        user,
    ]
    return [p for p in candidates if p is not None]


def scan_claude_settings_env(
    cwd: Path,
    *,
    settings_file: str | Path | None,
    env: Mapping[str, str],
    platform: str = sys.platform,
) -> tuple[list[EnvOverride], list[str]]:
    """Find guarded variables set in the ``env`` block of Claude settings.

    Args:
        cwd: Directory Claude runs in (project settings are read from it).
        settings_file: File passed to Claude as ``--settings``, if any;
            a relative path is taken relative to ``cwd``.
        env: Environment Claude starts with (home, ``CLAUDE_CONFIG_DIR``).
        platform: ``sys.platform`` value selecting paths and key matching.

    Returns:
        ``(errors, warnings)``: errors in source precedence order; warnings
        are one-line messages about unreadable or malformed files.
    """
    home = env.get("USERPROFILE" if platform == "win32" else "HOME")
    errors: list[EnvOverride] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for path in _sources(cwd, settings_file, env, platform):
        ident = os.path.normcase(str(path.resolve()))
        if ident in seen:
            continue
        shown = _display(path, home, platform)
        try:
            # Path.is_file re-raises e.g. PermissionError on an untraversable dir
            if not path.is_file():
                continue
        except OSError as exc:
            seen.add(ident)
            warnings.append(f"Cannot read Claude settings {shown}: {exc}")
            continue
        seen.add(ident)
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            warnings.append(f"Cannot read Claude settings {shown}: {exc}")
            continue
        if not isinstance(data, dict):
            warnings.append(
                f"Cannot read Claude settings {shown}: top level is not a JSON object"
            )
            continue
        env_block = data.get("env")
        if env_block is None:
            continue
        if not isinstance(env_block, dict):
            warnings.append(
                f"Cannot read Claude settings {shown}: 'env' is not a JSON object"
            )
            continue
        errors.extend(
            EnvOverride(shown, key)
            for key in env_block
            if _is_guarded(str(key), platform)
        )
    return errors, warnings


def raise_if_overridden(
    cwd: Path,
    *,
    settings_file: str | Path | None,
    env: Mapping[str, str],
    platform: str = sys.platform,
) -> list[str]:
    """Raise when a Claude settings file overrides a guarded variable.

    Args:
        cwd: See ``scan_claude_settings_env``.
        settings_file: See ``scan_claude_settings_env``.
        env: See ``scan_claude_settings_env``.
        platform: See ``scan_claude_settings_env``.

    Returns:
        The scan's warnings when no guarded variable is overridden.

    Raises:
        ClaudeSettingsEnvError: Naming the first finding, plus ``(+N more)``.
    """
    errors, warnings = scan_claude_settings_env(
        cwd, settings_file=settings_file, env=env, platform=platform
    )
    if errors:
        more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
        raise ClaudeSettingsEnvError(errors[0].message + more)
    return warnings
