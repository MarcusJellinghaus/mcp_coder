"""Run-folder I/O of epic mode.

Format and rules: ``docs/hub/watch-contract.md``, section Run folder.
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..model import IssueKey

SCRATCH = Path(".scratch")
"""Parent of every run folder, relative to the current folder."""

_ENTRY = re.compile(r"(?:(?P<repo>[^/#\s]+/[^/#\s]+)#)?(?P<issue>\d+)")
"""An entry string: ``"43"`` or ``"owner/repo#12"`` (the CLI's ``--issues`` item)."""

VERSION = 1
"""The only ``run.toml`` ``version`` the watch accepts."""

_LISTS = ("held", "merge_self", "added", "declined")
_ALLOWED = frozenset({*_LISTS, "version", "merge", "handoffs_done"})
_HANDOFF_KEYS = frozenset({"issue", "kind"})


def run_dir(epic: IssueKey, checkout: str | None) -> Path:
    """Return the run folder of an epic.

    ``.scratch/epic_run_<N>`` for the checkout's repo, else
    ``.scratch/epic_run_<owner>_<repo>_<N>``.

    Args:
        epic: The epic's ``(owner/repo, number)``.
        checkout: The ``owner/repo`` of the current folder's git remote
            (``None``: none); compared case-insensitively.

    Returns:
        The folder, relative to the current folder.
    """
    repo, number = epic
    if checkout is not None and checkout.lower() == repo.lower():
        return SCRATCH / f"epic_run_{number}"
    owner, name = repo.split("/", 1)
    return SCRATCH / f"epic_run_{owner}_{name}_{number}"


def write_status(path: Path, text: str) -> bool:
    """Replace ``path`` with ``text`` (UTF-8, as given) via ``<name>.tmp`` + ``os.replace``.

    A reader sees the old or the new file, never a half-written one. A
    failed write or replace (e.g. a Windows lock) leaves the old file; the
    caller retries on its next step.

    Args:
        path: The target file.
        text: The whole new content.

    Returns:
        ``True`` once replaced, ``False`` on an ``OSError``.
    """
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, path)
    except OSError:
        return False
    return True


@dataclass(frozen=True)
class Handoff:
    """A clear-cut hand-off the run fixed itself.

    Attributes:
        issue: The member.
        kind: ``"status-04"``, ``"status-07"`` or a failure label name.
    """

    issue: IssueKey
    kind: str


@dataclass(frozen=True)
class RunConfig:
    """The values of ``run.toml``; the defaults are those of a missing file.

    Keys are spelled as in the file; mapping to the registry spelling is the
    caller's job.

    Attributes:
        held: Members the run leaves alone.
        merge: The run merges its PRs; ``None``: config ``epic_run.merge`` decides.
        merge_self: Members the user merges.
        handoffs_done: Hand-offs the run fixed itself.
        added: Outside blockers taken into the run, in file order.
        declined: Outside blockers left out.
    """

    held: frozenset[IssueKey] = frozenset()
    merge: bool | None = None
    merge_self: frozenset[IssueKey] = frozenset()
    handoffs_done: tuple[Handoff, ...] = ()
    added: tuple[IssueKey, ...] = ()
    declined: frozenset[IssueKey] = frozenset()


def parse_entry(text: str, epic_repo: str) -> IssueKey:
    """Parse an entry string.

    ``"43"`` → ``(epic_repo, 43)``; ``"owner/repo#12"`` → ``("owner/repo", 12)``.

    Args:
        text: The entry string.
        epic_repo: The epic's ``owner/repo``, the repo of a bare number.

    Returns:
        The issue key, the repo spelled as given.

    Raises:
        ValueError: Anything else.
    """
    match = _ENTRY.fullmatch(text)
    if match is None:
        raise ValueError(f"bad entry {text!r} (expected N or owner/repo#N)")
    return (match["repo"] or epic_repo, int(match["issue"]))


def _entries(data: dict[str, Any], key: str, epic_repo: str) -> list[IssueKey]:
    """Return the entries of list field ``key`` (``[]`` when absent).

    Raises:
        ValueError: Not a list of strings, or a bad entry.
    """
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{key} must be a list of strings")
    return [parse_entry(v, epic_repo) for v in value]


def _handoffs(data: dict[str, Any], epic_repo: str) -> tuple[Handoff, ...]:
    """Return the ``handoffs_done`` tables (``()`` when absent).

    Raises:
        ValueError: Not a list of ``{ issue, kind }`` string tables, or a bad entry.
    """
    value = data.get("handoffs_done", [])
    if not isinstance(value, list):
        raise ValueError("handoffs_done must be a list of tables")
    handoffs: list[Handoff] = []
    for item in value:
        if (
            not isinstance(item, dict)
            or set(item) != _HANDOFF_KEYS
            or not isinstance(item["issue"], str)
            or not isinstance(item["kind"], str)
        ):
            raise ValueError(
                'handoffs_done items must be { issue = "<entry>", kind = "<kind>" }'
            )
        handoffs.append(Handoff(parse_entry(item["issue"], epic_repo), item["kind"]))
    return tuple(handoffs)


def parse_run_config(text: str, epic_repo: str) -> RunConfig:
    """Parse ``run.toml``.

    ``version = 1`` is required: an empty file or one without ``version``
    is what a non-atomic write leaves behind, not a choice of defaults.

    Args:
        text: The file's text.
        epic_repo: The epic's ``owner/repo``, the repo of a bare number.

    Returns:
        The values; absent fields keep their defaults.

    Raises:
        ValueError: TOML error, no or unsupported ``version``, unknown key,
            wrong type or bad entry (message names it).
    """
    data = tomllib.loads(text)
    if "version" not in data:
        raise ValueError(f"no version (expected version = {VERSION})")
    version = data["version"]
    if isinstance(version, bool) or version != VERSION:
        raise ValueError(f"unsupported version {version!r} (expected {VERSION})")
    unknown = sorted(set(data) - _ALLOWED)
    if unknown:
        raise ValueError(f"unknown key {', '.join(unknown)}")
    merge = data.get("merge")
    if merge is not None and not isinstance(merge, bool):
        raise ValueError("merge must be true or false")
    return RunConfig(
        held=frozenset(_entries(data, "held", epic_repo)),
        merge=merge,
        merge_self=frozenset(_entries(data, "merge_self", epic_repo)),
        handoffs_done=_handoffs(data, epic_repo),
        added=tuple(_entries(data, "added", epic_repo)),
        declined=frozenset(_entries(data, "declined", epic_repo)),
    )


class RunConfigReader:
    """Re-reads ``run.toml`` when its mtime changes; keeps the last good values.

    A file that goes missing keeps them too: ``save_file`` on Windows removes
    the target before its replace. Never writes or deletes the file.

    Attributes:
        config: The last good values; ``RunConfig()`` before any.
    """

    def __init__(self, path: Path, epic_repo: str) -> None:
        """Set up the reader; nothing is read yet.

        Args:
            path: The ``run.toml`` file.
            epic_repo: The epic's ``owner/repo``, the repo of a bare number.
        """
        self._path = path
        self._epic_repo = epic_repo
        self._mtime: int | None = None
        self.config = RunConfig()

    def read(self) -> str | None:
        """Refresh ``config`` when the file's mtime changed.

        A file that cannot be read is retried on the next call; a file that
        does not parse, or goes missing after it existed, is reported once
        per change and keeps the last good values.

        Returns:
            The ``note:`` text (no time stamp) of a file that does not parse
            or went missing, else ``None``.
        """
        try:
            mtime: int | None = self._path.stat().st_mtime_ns
        except FileNotFoundError:
            mtime = None
        except OSError:
            # e.g. PermissionError on Windows while save_file's unlink is pending
            return None
        if mtime == self._mtime:
            return None
        if mtime is None:
            self._mtime = None
            return "note: run.toml: missing; keeping the last good values"
        try:
            raw = self._path.read_bytes()
        except OSError:
            return None
        self._mtime = mtime
        try:
            self.config = parse_run_config(raw.decode("utf-8"), self._epic_repo)
        except ValueError as exc:
            return f"note: run.toml: {exc}; keeping the last good values"
        return None
